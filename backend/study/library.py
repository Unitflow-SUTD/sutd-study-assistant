"""Bounded local document indexing and lexical retrieval; no model or network."""
from collections import Counter
import hashlib
import io
import json
import math
import os
from pathlib import Path, PureWindowsPath
import posixpath
import re
import tempfile
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from pypdf import PdfReader, apply_configuration
from pypdf.errors import LimitReachedError, PyPdfError
from backend.assistant.materials import DRAWING, PAGE_FORMATS, PRESENTATION, REL, SUPPORTED, WORD, _paragraphs, list_materials


MAX_FILES = 100
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_TEXT_CHARS = 2_000_000
MAX_INDEX_CHARS = 3_000_000
MAX_SECTION_CHARS = 6000
MAX_SECTIONS = 2000
MAX_ARCHIVE_BYTES = 100 * 1024 * 1024
MAX_XML_BYTES = 8 * 1024 * 1024
MAX_PDF_PAGE_BYTES = 20 * 1024 * 1024


class StudyLibrary:
    def __init__(self, data_dir):
        self.cache_dir = Path(data_dir).resolve() / "extractions"

    def catalog(self, root):
        return list_materials(Path(root), formats=SUPPORTED | PAGE_FORMATS)

    def index(self, root, paths):
        if not isinstance(paths, list) or len(paths) > MAX_FILES:
            raise ValueError(f"请一次选择不超过 {MAX_FILES} 个资料文件。")
        root = Path(root).resolve()
        selected = dict(_selected_path(root, value) for value in paths)
        sources, characters = [], 0
        for relative, path in selected.items():
            source = self._source(path, relative)
            characters += sum(len(section["text"]) for section in source["sections"])
            if characters > MAX_INDEX_CHARS:
                raise ValueError("选中资料的可读文字超过 300 万字符，请缩小课程或文件范围后重试。")
            sources.append(source)
        return {"sources": sources}

    def _source(self, path, relative):
        source = {"path": relative, "name": path.name, "hash": "", "sections": [], "warnings": []}
        extension = path.suffix.lower().lstrip(".")
        if extension not in SUPPORTED and extension not in PAGE_FORMATS:
            source["warnings"] = ["暂不支持此格式；请选择 PDF、PPTX、DOCX、TXT 或 Markdown。"]
            return source
        try:
            with path.open("rb") as stream:
                data = stream.read(MAX_FILE_BYTES + 1)
            if len(data) > MAX_FILE_BYTES:
                source["warnings"] = [f"文件超过 {MAX_FILE_BYTES // (1024 * 1024)} MB，未提取；请拆分后再选择。"]
                return source
            source["hash"] = hashlib.sha256(data).hexdigest()
            if extension == "ppt":
                source["warnings"] = ["旧版 PPT 支持原页阅读和问图。需要按文字检索时，请将讲义另存为 PPTX 或 PDF。"]
                return source
            cache = self.cache_dir / f"v1-{extension}-{source['hash']}.json"
            extracted = self._cached(cache)
            if extracted is None:
                extracted = _extract(data, extension)
                source.update(extracted)
                try:
                    self._save(cache, extracted)
                except OSError:
                    source["warnings"] = [*source["warnings"], "本机索引缓存无法保存；本次仍可阅读，重开后需重新提取。"]
                return source
            source.update(extracted)
        except OSError:
            source["warnings"] = ["无法读取或保存资料索引，请检查文件和本机数据目录权限。"]
        return source

    @staticmethod
    def _cached(path):
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if (isinstance(value, dict) and set(value) == {"sections", "warnings"}
                    and isinstance(value["sections"], list) and isinstance(value["warnings"], list)
                    and all(isinstance(warning, str) for warning in value["warnings"])
                    and all(isinstance(section, dict) and set(section) == {"id", "label", "text"}
                        and all(isinstance(field, str) for field in section.values())
                        and len(section["text"]) <= MAX_SECTION_CHARS for section in value["sections"])
                    and sum(len(section["text"]) for section in value["sections"]) <= MAX_TEXT_CHARS):
                return value
        except (OSError, ValueError):
            pass
        return None

    def _save(self, path, value):
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.cache_dir,
                                             delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(value, stream, ensure_ascii=False)
            os.replace(temporary, path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    @staticmethod
    def search(sources, query, limit=6):
        if not isinstance(query, str) or len(query) > 2000 or type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("请输入不超过 2000 字的检索问题，结果数量需为 1 至 50。")
        terms = set(_terms(query))
        if not terms:
            return []
        candidates = [(source["path"], section,
                       Counter(term for term in _terms(section["text"]) if term in terms))
                      for source in sources for section in source["sections"]]
        frequency = Counter(term for term in terms for _, _, counts in candidates if term in counts)
        hits = []
        for path, section, counts in candidates:
            score = sum((1 + math.log(counts[term])) * math.log(1 + len(candidates) / frequency[term])
                        for term in terms if counts[term])
            if score:
                score /= 1 + math.log(1 + len(section["text"])) / 8
                hits.append((score, {"path": path, **section}))
        return [value for _, value in sorted(hits, key=lambda item: -item[0])[:limit]]


def search(sources, query, limit=6):
    """Search already selected sources; this entry point never reads the disk."""
    return StudyLibrary.search(sources, query, limit)


def _selected_path(root, value):
    if (not isinstance(value, str) or not value or "\x00" in value or ":" in value
            or PureWindowsPath(value).anchor or ".." in Path(value).parts):
        raise ValueError("只能选择当前资料目录内的相对文件路径。")
    path = (root / value).resolve()
    if not path.is_relative_to(root):
        raise ValueError("只能选择当前资料目录内的文件，不能使用指向外部的链接。")
    if not path.is_file():
        raise ValueError("资料文件不存在，请刷新资料列表后重试。")
    return path.relative_to(root).as_posix(), path


def _extract(data, extension):
    sections, warnings = [], []
    remaining = MAX_TEXT_CHARS
    try:
        for number, (identifier, label, text) in enumerate(_raw_sections(data, extension, warnings), 1):
            if number > MAX_SECTIONS:
                warnings.append(f"资料超过 {MAX_SECTIONS} 个定位单元，后续内容未索引，请拆分文件。")
                break
            text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
            if not text:
                continue
            truncated = len(text) > remaining
            text = text[:remaining]
            chunks = [text[start:start + MAX_SECTION_CHARS] for start in range(0, len(text), MAX_SECTION_CHARS)]
            for part, chunk in enumerate(chunks, 1):
                split = len(chunks) > 1
                sections.append({"id": f"{identifier}-part-{part}" if split else identifier,
                    "label": f"{label}（第 {part} 部分）" if split else label, "text": chunk})
            remaining -= len(text)
            if truncated or remaining == 0:
                warnings.append(f"可提取文字达到 {MAX_TEXT_CHARS} 字符上限，后续内容未索引，请拆分文件。")
                break
    except UnicodeError:
        warnings.append("文本文件需使用 UTF-8 或 UTF-16 编码。")
    except ExtractionBoundary as error:
        warnings.append(str(error))
    except LimitReachedError:
        warnings.append("PDF 内容处理达到安全上限，后续内容未提取；请拆分或简化文件。")
    except (OSError, ValueError, KeyError, RuntimeError, TypeError, EOFError, BadZipFile, ET.ParseError, PyPdfError):
        warnings.append("无法完整解析该资料，请检查文件是否损坏；已提取的片段仍可阅读。")
    if not sections and not warnings:
        warnings.append("该资料没有可提取文字；图片内容不会自动进行 OCR。")
    return {"sections": sections, "warnings": warnings}


class ExtractionBoundary(ValueError):
    pass


def _raw_sections(data, extension, warnings):
    if extension in {"txt", "md"}:
        encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        text = data.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")
        for number, paragraph in enumerate(re.split(r"\n\s*\n", text), 1):
            yield f"paragraph-{number}", f"第 {number} 段", paragraph
    elif extension == "pdf":
        with apply_configuration(maximum_declared_stream_length=MAX_PDF_PAGE_BYTES,
                array_based_stream_maximum_output_length=MAX_PDF_PAGE_BYTES,
                zlib_maximum_output_length=MAX_PDF_PAGE_BYTES, lzw_maximum_output_length=MAX_PDF_PAGE_BYTES,
                run_length_maximum_output_length=MAX_PDF_PAGE_BYTES,
                stream_decoding_work_maximum_length=MAX_PDF_PAGE_BYTES * 4):
            reader = PdfReader(io.BytesIO(data), strict=True)
            if reader.is_encrypted:
                raise ExtractionBoundary("PDF 已加密，请先解除密码保护后再选择。")
            for number, page in enumerate(reader.pages, 1):
                if number > MAX_SECTIONS:
                    raise ExtractionBoundary(f"PDF 超过 {MAX_SECTIONS} 页，后续内容未索引，请拆分文件。")
                contents = page.get_contents()
                if contents is not None and len(contents.get_data()) > MAX_PDF_PAGE_BYTES:
                    warnings.append(f"第 {number} 页的展开内容过大，未提取，请拆分或简化该页。")
                    continue
                text = page.extract_text() or ""
                if not text.strip():
                    warnings.append(f"第 {number} 页没有可提取文字，可能为空白页或扫描页；图片文字需先 OCR。")
                yield f"page-{number}", f"第 {number} 页", text
    else:
        with ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > 20_000 or sum(info.file_size for info in members) > MAX_ARCHIVE_BYTES:
                raise ExtractionBoundary("Office 文件展开内容过大，未提取；请拆分后再选择。")
            if extension == "docx":
                document = _xml(archive, "word/document.xml")
                if any(info.filename.startswith(("word/header", "word/footer", "word/footnotes", "word/endnotes")) for info in members):
                    warnings.append("仅提取文档正文和表格；页眉、页脚、脚注与尾注未索引。")
                for number, paragraph in enumerate(document.iter(f"{{{WORD}}}p"), 1):
                    yield f"paragraph-{number}", f"第 {number} 段", _paragraphs(paragraph, WORD)
            else:
                presentation = _xml(archive, "ppt/presentation.xml")
                targets = {relation.get("Id"): relation for relation in _xml(archive, "ppt/_rels/presentation.xml.rels")}
                slides = presentation.findall(f"{{{PRESENTATION}}}sldIdLst/{{{PRESENTATION}}}sldId")
                for number, slide in enumerate(slides, 1):
                    relation = targets[slide.attrib[f"{{{REL}}}id"]]
                    if relation.get("TargetMode") == "External":
                        raise ExtractionBoundary("演示文稿含外部幻灯片链接，未读取外部内容；请保存为完整的本地 PPTX。")
                    target = relation.attrib["Target"]
                    member = posixpath.normpath(posixpath.join("ppt", target)) if not target.startswith("/") else target.lstrip("/")
                    if not member.startswith("ppt/") or "\\" in member:
                        raise ExtractionBoundary("演示文稿的幻灯片路径无效，已停止提取。")
                    text = _paragraphs(_xml(archive, member), DRAWING)
                    if not text.strip():
                        warnings.append(f"第 {number} 张幻灯片没有可提取文字；图片内容需先 OCR。")
                    yield f"slide-{number}", f"第 {number} 张幻灯片", text
                if any(info.filename.startswith("ppt/notesSlides/") for info in members):
                    warnings.append("仅提取幻灯片正文；演讲者备注未索引。")


def _xml(archive, member):
    if archive.getinfo(member).file_size > MAX_XML_BYTES:
        raise ExtractionBoundary("Office 文本结构过大，后续内容未提取；请拆分文件。")
    data = archive.read(member)
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ExtractionBoundary("Office 文件包含不支持的 XML 声明，已停止提取。")
    return ET.fromstring(data)


_STOP_WORDS = {"a", "an", "the", "is", "are", "of", "to", "in", "and", "or", "what", "why", "how",
               "does", "do", "can", "please", "explain", "work", "it", "this", "that"}


def _terms(text):
    for word in re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", text.casefold()):
        if "\u3400" <= word[0] <= "\u9fff":
            yield from (word[index:index + 2] for index in range(max(1, len(word) - 1)))
        elif word not in _STOP_WORDS:
            yield word
