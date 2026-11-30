"""Scoped passage retrieval with a persistent content-addressed embedding cache."""
from array import array
from collections import Counter, OrderedDict
from contextlib import closing, contextmanager
from dataclasses import dataclass
from functools import lru_cache
import hashlib
from itertools import batched
import json
import math
from pathlib import Path
import re
import sqlite3
import threading

import httpx

from .library import _terms
from unitflow_otp.contracts import OtpError
from unitflow_otp.vault import WindowsProtector


CLOUD_MODEL = "text-embedding-v4"
CLOUD_URL = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/embeddings"
CLOUD_DIMENSIONS = 512
KEY_ENTROPY = b"unitflow-study-embedding-qwen-sg-v1"
_WORDS = re.compile(r"[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+|[^\s]")
_HAN = re.compile(r"[\u3400-\u9fff]")
_CODE_WORDS = re.compile(r"[a-z0-9]+(?:[_.:+/-][a-z0-9]+)*", re.ASCII)
_ENGLISH_QUESTION = re.compile(r"\b(?:the|what|which|why|how|who|does|can|explain|describe|please)\b", re.I | re.ASCII)
_NEUTRAL_QUERIES = {
    "zh": ("请根据课程资料回答这个问题。", "这是为什么？", "请解释一下。"),
    "en": ("Please answer the question using the course material.", "Why does this happen?", "Please explain."),
}


@lru_cache(maxsize=2)
def _query_baseline(language):
    from .local_embeddings import embed
    vectors = embed(list(_NEUTRAL_QUERIES[language]), query=True)
    return [sum(column) / len(vectors) for column in zip(*vectors, strict=True)]


def _calibrated_local_query(query, vector):
    # E5 assigns high cosine to generic passages in the question's language.
    # Subtracting their affinity to neutral questions in that language measures
    # how much the student's actual subject adds. Document vectors stay reusable.
    if re.search(r"[\u3040-\u30ff\uac00-\ud7af]", query):
        return vector
    han = len(_HAN.findall(query))
    if han and han >= len(re.findall(r"[a-zA-Z]+", query)):
        language = "zh"
    elif _ENGLISH_QUESTION.search(query):
        language = "en"
    else:
        return vector
    return array("f", (x - baseline for x, baseline in zip(vector, _query_baseline(language), strict=True)))


def _identifiers(text):
    return {word for word in _CODE_WORDS.findall(text.casefold())
            if any(c.isalpha() for c in word) and (any(c.isdigit() for c in word) or "_" in word)}


def _named_score(passage, needle, identifiers):
    # Course and week names disambiguate identically named lecture files.
    names = {passage.root_name, *passage.source_path.split("/")}
    score = sum(len(part) for part in names if len(part) >= 2 and part.casefold() in needle)
    if identifiers:
        score += sum(len(code) for code in identifiers.intersection(_identifiers(passage.text)))
    return score


def _query_terms(text):
    terms = set(_terms(text))
    # Keep single-character searches (e.g. 水); an isolated Han character among
    # the terms of a longer natural-language question is a weak lexical signal.
    return {term for term in terms if not _HAN.fullmatch(term)} if len(terms) > 1 else terms


class StudyModelError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class EmbeddingError(StudyModelError):
    def __init__(self, message, code="embedding_response"):
        super().__init__(code, message)


@dataclass(frozen=True)
class Passage:
    path: str
    identifier: str
    label: str
    text: str
    digest: str
    root_name: str
    source_path: str

    @property
    def location(self):
        return self.path, self.identifier

    def hit(self):
        return {"path": self.path, "id": self.identifier, "label": self.label, "text": self.text,
                "rootName": self.root_name, "sourcePath": self.source_path}


# The window stays inside a single citation location. Each Han character is
# counted individually so mixed Chinese and English get comparable windows.
def passages(sources):
    for source in sources:
        for section in source["sections"]:
            text = section["text"].strip()
            tokens = tuple(_WORDS.finditer(text))
            for start in range(0, len(tokens), 160):
                end = min(start + 200, len(tokens))
                excerpt = text[tokens[start].start():tokens[end - 1].end()]
                # A chemical formula, continuous source code or URL can be a single long token.
                for offset in range(0, len(excerpt), 900):
                    window = excerpt[offset:offset + 900]
                    yield Passage(source["path"], section["id"], section["label"], window,
                                  hashlib.sha256(window.encode("utf-8")).hexdigest(),
                                  source.get("rootName", ""), source.get("sourcePath", source["name"]))
                if end == len(tokens):
                    break


def _model(provider):
    if provider == "local":
        from .local_embeddings import MODEL_ID, DIMENSIONS
        return MODEL_ID, DIMENSIONS
    return (CLOUD_MODEL, CLOUD_DIMENSIONS) if provider == "qwen" else ("", 0)


def _unit_vector(values, dimensions):
    if not isinstance(values, (tuple, list)) or len(values) != dimensions or any(
            type(x) not in (float, int) or not -1e50 < x < 1e50 for x in values):
        raise EmbeddingError("向量服务返回了无效维度或数值，请检查模型后重试。")
    norm = math.hypot(*values)
    if not norm or not math.isfinite(norm):
        raise EmbeddingError("向量服务返回了无效向量，请重试。")
    return array("f", (x / norm for x in values))


def _shortlist(previous, candidates, count):
    for score, passage in candidates:
        location = passage.location
        if score > 0 and (location not in previous or score > previous[location][0]):
            previous[location] = (score, passage)
    return dict(sorted(previous.items(), key=lambda item: -item[1][0])[:count])


class SemanticIndex:
    def __init__(self, data_dir, *, transport=None):
        self.database = Path(data_dir) / "embedding-index.sqlite3"
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.transport = transport
        self.batch_lock = threading.RLock()
        self.queries = OrderedDict()
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS embedding_preferences (
                    id INTEGER PRIMARY KEY CHECK(id=1), provider TEXT NOT NULL, cloud_key BLOB);
                INSERT OR IGNORE INTO embedding_preferences VALUES (1,'local',NULL);
                CREATE TABLE IF NOT EXISTS vectors (
                    engine TEXT NOT NULL, digest TEXT NOT NULL, vector BLOB NOT NULL,
                    PRIMARY KEY(engine,digest)) WITHOUT ROWID;
            """)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.database, timeout=15)) as db, db:
            yield db

    def settings(self):
        with self.connect() as db:
            provider, saved = db.execute("SELECT provider, cloud_key IS NOT NULL FROM embedding_preferences WHERE id=1").fetchone()
        return {"provider": provider, "model": _model(provider)[0], "keySaved": provider == "qwen" and bool(saved)}

    def configure(self, changes):
        if not isinstance(changes, dict) or set(changes) - {"provider", "apiKey", "forgetKey"}:
            raise ValueError("向量设置包含不支持的选项。")
        forget = changes.get("forgetKey", False)
        key = changes.get("apiKey")
        if type(forget) is not bool or (forget and key is not None):
            raise ValueError("请选择保存或移除向量服务密钥。")
        if key is not None and (not isinstance(key, str) or not re.fullmatch(r"[!-~]{1,512}", key.strip())):
            raise ValueError("向量 API Key 格式无效。")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current, encrypted = db.execute("SELECT provider,cloud_key FROM embedding_preferences WHERE id=1").fetchone()
            provider = changes.get("provider", current)
            if provider not in ("off", "local", "qwen"):
                raise ValueError("请选择本机向量、千问向量或关键词检索。")
            if provider != "qwen" and (key is not None or forget):
                raise ValueError("请先选择千问向量服务，再编辑它的 Key。")
            if key is not None:
                try:
                    encrypted = WindowsProtector().protect(key.strip().encode("ascii"), KEY_ENTROPY)
                except (OSError, OtpError):
                    raise EmbeddingError("无法在当前 Windows 账户保存向量 API Key。") from None
            if forget:
                encrypted = None
            db.execute("UPDATE embedding_preferences SET provider=?, cloud_key=? WHERE id=1", (provider, encrypted))
        return self.settings()

    def _cloud_key(self):
        with self.connect() as db:
            provider, encrypted = db.execute("SELECT provider,cloud_key FROM embedding_preferences WHERE id=1").fetchone()
        if provider != "qwen":
            raise EmbeddingError("向量服务设置已更改，请重新开始操作。")
        if not encrypted:
            raise EmbeddingError("请在设置中保存千问新加坡向量 API Key，或选择本机向量。", "embedding_auth")
        try:
            return WindowsProtector().unprotect(encrypted, KEY_ENTROPY).decode("ascii")
        except (OSError, OtpError, ValueError):
            raise EmbeddingError("当前账户无法解密向量 API Key，请重新保存。", "embedding_auth") from None

    def _embed(self, provider, dimensions, texts, *, query=False):
        if provider == "local":
            from .local_embeddings import embed
            try:
                vectors = embed(texts, query=query)
            except Exception as error:
                # The native tokenizer and ONNX runtime use their own exception types.
                raise EmbeddingError("本机向量计算失败，请确认已完整解压 Unitflow 后重试。", "embedding_local") from error
        else:
            key = self._cloud_key()
            payload = {"model": CLOUD_MODEL, "dimensions": dimensions, "input": texts, "encoding_format": "float"}
            try:
                with httpx.Client(transport=self.transport, follow_redirects=False, trust_env=False,
                                  timeout=httpx.Timeout(45, connect=10)) as client, client.stream(
                        "POST", CLOUD_URL, headers={"Authorization": f"Bearer {key}"}, json=payload) as response:
                    if response.status_code in (401, 403):
                        raise EmbeddingError("向量 API Key 无效或地区不匹配，请检查千问新加坡设置。", "embedding_auth")
                    if response.status_code in (402, 429):
                        raise EmbeddingError("向量服务的额度或速率已达上限。已完成的批次已保存，可稍后重试。", "embedding_rate")
                    if response.status_code != 200:
                        raise EmbeddingError("千问向量服务没有完成请求。已完成的批次已保存，可重试。")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > 1_000_000:
                            raise EmbeddingError("向量服务返回内容过大，请重试。")
                rows = sorted(json.loads(body)["data"], key=lambda row: row["index"])
                if any(type(row["index"]) is not int for row in rows) or [r["index"] for r in rows] != list(range(len(texts))):
                    raise ValueError()
                vectors = [r["embedding"] for r in rows]
            except httpx.HTTPError:
                raise EmbeddingError("无法连接千问向量服务，请检查网络后重试。", "embedding_network") from None
            except EmbeddingError:
                raise
            except (TypeError, IndexError, KeyError, ValueError, UnicodeError):
                raise EmbeddingError("向量服务返回格式无效，请重试。") from None
        if len(vectors) != len(texts):
            raise EmbeddingError("向量服务返回数量与请求不一致。")
        return [_unit_vector(vector, dimensions) for vector in vectors]

    @staticmethod
    def _cached(db, engine, passages, dimension):
        keys = {p.digest for p in passages}
        marks = ",".join("?" for _ in keys)
        rows = db.execute(f"SELECT digest,vector FROM vectors WHERE engine=? AND digest IN ({marks})",
                          (engine, *keys))
        return {digest: array("f", data) for digest, data in rows if len(data) == dimension * 4}

    def _vectors(self, db, settings, batch, build):
        provider, engine = settings["provider"], settings["model"]
        if provider == "off":
            return {}
        dimension = _model(provider)[1]
        cached = self._cached(db, engine, batch, dimension)
        if not build or all(p.digest in cached for p in batch):
            return cached
        # A background indexer and the first question can reach the same new page.
        # Recheck inside the shared lock before requesting or paying for its embedding.
        with self.batch_lock:
            if self.settings()["provider"] != provider:
                raise EmbeddingError("向量服务设置已更改，请重新开始操作。")
            cached = self._cached(db, engine, batch, dimension)
            missing = {p.digest: p.text for p in batch if p.digest not in cached}
            if missing:
                encoded = self._embed(provider, dimension, list(missing.values()))
                fresh = dict(zip(missing, encoded, strict=True))
                with db:
                    db.executemany("INSERT OR REPLACE INTO vectors VALUES(?,?,?)",
                                   ((engine, digest, vector.tobytes()) for digest, vector in fresh.items()))
                cached.update(fresh)
            return cached

    def index(self, sources, *, build=False, progress=None, local_only=False):
        settings = self.settings()
        if local_only and settings["provider"] != "local":
            raise InterruptedError("本地自动索引已暂停。")
        total = indexed = 0
        report = {"provider": settings["provider"], "model": settings["model"], "total": 0, "indexed": 0,
                  "status": "off" if settings["provider"] == "off" else "empty"}
        if settings["provider"] == "off":
            return report
        with self.connect() as db:
            for batch in batched(passages(sources), 10):
                cached = self._vectors(db, settings, batch, build)
                total += len(batch)
                indexed += sum(p.digest in cached for p in batch)
                report.update(total=total, indexed=indexed, status="partial")
                if progress is not None:
                    progress(dict(report))
        if total and indexed == total:
            report["status"] = "ready"
        return report

    def _query(self, settings, query):
        engine = settings["model"]
        key = (engine, query)
        with self.batch_lock:
            if settings["provider"] == "qwen":
                self._cloud_key()  # A forgotten key must also disable cached-query use.
            if key not in self.queries:
                vector = self._embed(settings["provider"], _model(settings["provider"])[1], [query], query=True)[0]
                self.queries[key] = _calibrated_local_query(query, vector) if settings["provider"] == "local" else vector
                if len(self.queries) > 64:
                    self.queries.popitem(last=False)
            self.queries.move_to_end(key)
            return self.queries[key]

    def retrieve(self, sources, query, limit=6, *, offline=False, on_index=None):
        if not isinstance(query, str) or len(query) > 6000 or type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("检索问题最多 6000 字，请选择 1 至 50 条结果。")
        if not query.strip():
            return []
        settings = self.settings()
        if offline and settings["provider"] == "qwen":
            settings = {"provider": "off", "model": ""}
        query_terms = _query_terms(query)
        identifiers = _identifiers(query)
        dense, lexical, named = {}, {}, {}
        needle = query.casefold()
        query_vector = None
        total = indexed = 0
        with self.connect() as db:
            for batch in batched(passages(sources), 10):
                cache = self._vectors(db, settings, batch, settings["provider"] == "local")
                total += len(batch)
                indexed += sum(p.digest in cache for p in batch)
                if cache and query_vector is None:
                    query_vector = self._query(settings, query[:1200])
                dense_candidates, lexical_candidates, named_candidates = [], [], []
                for p in batch:
                    if p.digest in cache:
                        similarity = math.sumprod(cache[p.digest], query_vector)
                        dense_candidates.append((1 + similarity, p))
                    counts = Counter(term for term in _terms(p.text) if term in query_terms)
                    if counts:
                        score = sum(1 + math.log(n) for n in counts.values()) / (1 + math.log1p(len(p.text)) / 8)
                        lexical_candidates.append((score, p))
                    named_score = _named_score(p, needle, identifiers)
                    if named_score:
                        named_candidates.append((named_score, p))
                dense = _shortlist(dense, dense_candidates, limit * 3)
                lexical = _shortlist(lexical, lexical_candidates, limit * 3)
                named = _shortlist(named, named_candidates, limit * 3)
        if on_index is not None and settings["provider"] != "off":
            on_index({"provider": settings["provider"], "model": settings["model"],
                      "total": total, "indexed": indexed,
                      "status": ("ready" if indexed == total else "partial") if total else "empty"})
        # One accidental word match should not count as a second full vote.
        # Weight the lexical reciprocal rank by coverage of distinct query terms.
        scores = {loc: 1 / rank for rank, loc in enumerate(dense, 1)}
        excerpts = {loc: passage for loc, (_, passage) in dense.items()}
        for rank, (loc, (_, passage)) in enumerate(lexical.items(), 1):
            coverage = len(query_terms.intersection(_terms(passage.text))) / len(query_terms)
            lexical_vote = coverage / rank
            if lexical_vote >= scores.get(loc, 0):
                excerpts[loc] = passage
            scores[loc] = scores.get(loc, 0) + lexical_vote
        for loc, (_, passage) in named.items():
            scores.setdefault(loc, 0)
            excerpts.setdefault(loc, passage)
            if identifiers and identifiers.intersection(_identifiers(passage.text)):
                excerpts[loc] = passage
        # A named course may contain many pages. Dense/lexical survivors from
        # that course still compete after the bounded name-only shortlist fills.
        def order(loc):
            match = named[loc][0] if loc in named else _named_score(excerpts[loc], needle, identifiers)
            return match, scores[loc]
        ranked = sorted(scores, key=order, reverse=True)
        return [excerpts[loc].hit() for loc in ranked[:limit]]
