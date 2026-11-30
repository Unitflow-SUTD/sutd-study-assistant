# Local embedding model

`manifest.json` pins the local search model (`intfloat/multilingual-e5-small`, quantized ONNX build from `Xenova/multilingual-e5-small`) by revision and SHA-256.

`model_quantized.onnx` and `tokenizer.json` are not stored in Git. Download them from the pinned Hugging Face revision into this folder, or copy them from `resources/app/assets/embeddings/` in the Windows release ZIP. Check both files against the SHA-256 values in `manifest.json`.

本地检索模型的权重和分词器文件不进入 Git。请按 `manifest.json` 中固定的版本下载，或从 Windows 发布包的 `resources/app/assets/embeddings/` 复制，并核对 SHA-256。
