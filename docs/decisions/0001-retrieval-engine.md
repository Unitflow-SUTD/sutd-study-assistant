# ADR 0001：检索问答引擎不使用 AnythingLLM，改为自建本地后端

- 状态：**已实施，原因待团队补充**
- 记录日期：2026-11-30
- 关联：#3（验证 AnythingLLM 核心 API 与分发路径）、#4（验证云端聊天与本地 embedding 组合）

## 问题

10 月的方案（README、`docs/architecture.md` 初版、`tasks/plan.md`）计划复用 AnythingLLM 开源核心作为本地检索问答（RAG）服务，嵌入模型依赖 Ollama。0.7.0 源码中两者都没有使用。需要把实际选择和依据记录下来，方便汇报和后续维护。

## 候选

| 方案 | 说明 |
|---|---|
| A. AnythingLLM 核心作为本地服务 | 10 月方案。需要由客户端启动并管理一个独立服务，通过其 API 上传文档、建立工作区、问答 |
| B. 自建 Python 后端（实际采用） | FastAPI 后端直接负责解析、检索、调用聊天模型和校验引用，与 Electron 一起打包 |

## 选择

方案 B。0.7.0 中的实际做法（详见 [架构说明](../architecture.md)）：

- 解析：pypdf 处理 PDF，自写解析器处理 PPTX / DOCX，记录页码或段落位置。
- 检索：关键词打分 + 向量相似度，只在所选课程和周范围内检索；向量按内容哈希缓存在本机 SQLite。
- 嵌入：随包的 `intfloat/multilingual-e5-small` INT8 ONNX 模型，用 ONNX Runtime 在 CPU 上离线运行，不需要 Ollama。按模型说明，查询加 `query: `、段落加 `passage: ` 前缀。
- 问答：模型通过 `search_materials` / `read_section` 工具补读资料；后端校验每条引用都来自本次实际发给模型的段落，否则拒绝并要求修正。

## 证据

**能从源码直接确认的事实：**

- `backend/`、`electron/` 中没有任何 AnythingLLM 或 Ollama 的引用。
- 嵌入模型版本和 SHA-256 固定在 `assets/embeddings/manifest.json`（revision `761b726d…`，MIT 许可）。
- 引用校验逻辑在 `backend/study/model.py`（`StudyCitationError`）。

**尚无记录的：**

- #3 中对 AnythingLLM 的实际验证结果（是否试过、遇到什么问题）。
- 两种方案在安装体积、启动时间、引用定位准确度上的对比数据。

## 放弃方案 A 的原因

> **待团队补充。** 请写 0.7.0 的开发者把当时的实际原因写在这里，例如分发与打包难度、引用能否定位到页码、对内部数据库结构的依赖、安装体积等，并附上 #3 的验证记录。没有实测的内容请标注为"推测"。

## 影响与限制

- 优点（设计层面，未实测）：一个安装包内完成全部功能，学生不需要另装服务；引用校验和课程范围由自己的代码控制。
- 代价：检索、解析、引用校验都要自己维护和测试；目前后端只有 TOTP 模块有自动化测试。
- 嵌入模型较小（384 维），对长文档和专业术语的检索效果需要在 W6 评价中实测。
- 密钥保存依赖 Windows DPAPI，因此只支持 Windows。

## 参考资料

- AnythingLLM：<https://github.com/Mintplex-Labs/anything-llm>
- multilingual-e5-small 模型说明（含 `query:` / `passage:` 前缀要求）：<https://huggingface.co/intfloat/multilingual-e5-small>
- ONNX Runtime：<https://onnxruntime.ai/docs/>
- Windows DPAPI `CryptProtectData`：<https://learn.microsoft.com/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata>
