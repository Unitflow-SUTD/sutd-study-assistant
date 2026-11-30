"""CPU inference for the bundled multilingual E5 encoder. No network access."""
import os
from pathlib import Path
import threading

MODEL_ID = "multilingual-e5-small-int8-761b726-v1"
DIMENSIONS = 384

_runtime = None
_init_lock = threading.Lock()


def _load():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    directory = Path(__file__).resolve().parents[2] / "assets" / "embeddings"
    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    options = ort.SessionOptions()
    options.intra_op_num_threads = min(4, os.cpu_count() or 1)
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(directory / "model_quantized.onnx"), options,
                                   providers=["CPUExecutionProvider"])
    return tokenizer, session


def embed(texts: list[str], *, query: bool = False) -> list[list[float]]:
    if not texts:
        return []
    import numpy as np

    global _runtime
    with _init_lock:
        if _runtime is None:
            _runtime = _load()
        tokenizer, session = _runtime
    prefix = "query: " if query else "passage: "
    vectors = []
    for start in range(0, len(texts), 8):
        encodings = tokenizer.encode_batch([prefix + text for text in texts[start:start + 8]])
        mask = np.asarray([encoding.attention_mask for encoding in encodings], dtype=np.int64)
        inputs = {"input_ids": np.asarray([encoding.ids for encoding in encodings], dtype=np.int64),
                  "attention_mask": mask,
                  "token_type_ids": np.asarray([encoding.type_ids for encoding in encodings], dtype=np.int64)}
        hidden = session.run(["last_hidden_state"], inputs)[0]
        # L2-normalizing the sum of the unpadded tokens equals normalizing their mean.
        pooled = np.einsum("bsh,bs->bh", hidden, mask.astype(np.float32))
        pooled /= np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
        vectors.extend(pooled.tolist())
    return vectors
