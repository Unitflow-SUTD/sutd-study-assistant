# 最终技术汇报要点 / Final presentation notes

对应任务：#26。2026-11-30 根据 0.7.0 源码起草，**标有【待填写】的部分需要三位成员补充**。

汇报原则：只讲实际实现；评价部分严格区分「目标」「已测结果」「未测能力」。目前仓库中**没有任何实测评价记录**（#20、#21 未完成），不要把目标说成结果。

## 建议结构（约 10 分钟，【待填写：实际时长】）

| # | 部分 | 时长 | 讲者 |
|---|---|---|---|
| 1 | 用户问题 | 1 分钟 | 【待填写】 |
| 2 | 产品演示 | 3 分钟 | 【待填写】，脚本见 [final-script.md](final-script.md) |
| 3 | 架构与数据流 | 2 分钟 | 【待填写】 |
| 4 | 关键取舍 | 1.5 分钟 | 【待填写】 |
| 5 | 评价与限制 | 1.5 分钟 | 【待填写】 |
| 6 | 个人贡献与学习 | 1 分钟 | 三人各一句 |

## 1. 用户问题 / Problem

**中文：** SUTD MTD 学生的课件分散在 eDimension 各周页面中。复习或写作业时，要先找到资料，再在长课件里找到相关页。通用 AI 能解释概念，但不知道"老师在这门课里怎么讲"，也可能编造出处。

**English:** Course materials are spread across weekly eDimension pages. Students first have to find the right file, then the right page. General chatbots explain concepts but do not know how this course teaches them, and may invent sources.

## 2. 我们做了什么 / What we built

**中文：** 一个 Windows 桌面学习助手：同步或导入课程资料 → 在所选课程和周范围内检索 → 由学生自选的大模型回答 → 每条结论附可点开的原文引用。

**English:** A Windows study assistant: sync or import course files → retrieve within the selected course and weeks → answer with the student's chosen model → every course-based claim links to the original page.

## 3. 架构与数据流 / Architecture

用 [架构说明](../architecture.md) 中的整体图和问答时序图。讲清三件事：

1. **三层**：Electron 界面 → 本地 FastAPI 后端（只监听本机，需要随机 token）→ 文件、索引和模型服务。
2. **检索在本地**：解析课件 → 关键词 + 向量检索 → 嵌入模型 multilingual-e5-small 在本机 CPU 离线运行。
3. **什么会离开电脑**：只有问题和检索到的片段，发给学生自己选择的聊天服务商。课件原文件、索引、密钥都留在本机。

**English:** Three layers (Electron UI, a local FastAPI backend bound to localhost with a per-launch token, local files and index). Retrieval and embeddings run locally on the CPU. Only the question and the retrieved passages go to the student's chosen chat provider.

## 4. 关键取舍 / Key trade-offs

| 取舍 | 我们的选择 | 代价 |
|---|---|---|
| 复用 AnythingLLM 还是自建 | 自建后端（[ADR 0001](../decisions/0001-retrieval-engine.md)）【待填写：真实原因】 | 检索、解析、引用校验都要自己维护和测试 |
| 嵌入模型放本地还是云端 | 默认本地小模型，可选云端 | 384 维小模型，检索效果需实测 |
| 引用怎么保证可信 | 模型只能引用本次实际发给它的段落，否则拒绝并要求修正 | 偶尔需要多一轮请求 |
| 支持哪些平台 | 只做 Windows | 密钥加密依赖 Windows DPAPI，Mac 用户无法使用 |

## 5. 评价与限制 / Evaluation and limits

**已测（有记录）：**
- 发布包 4377 个文件的 SHA-256 校验全部一致。
- TOTP 模块 9 个单元测试在 macOS 上通过。
- 【待填写：Windows 安装验收结果（#24）】

**目标，尚未实测（不能当成结果讲）：**
- 引用是否真的支持回答结论（#14、#21）。
- 与普通聊天 AI 相比是否更有帮助（#20、#21）。
- 学生试用体验（#22）。

**已知限制：** 只支持 Windows；前端源码未入库、无法从仓库重建；没有 OCR；后端自动化测试很少。

## 6. 个人贡献与学习 / Contributions

| 成员 | 负责的一项实现 | 一项取舍 | 学到了什么 |
|---|---|---|---|
| 【待填写】 | | | |
| 【待填写】 | | | |
| 【待填写】 | | | |

## 答辩准备：#26 要求能回答的问题

**为什么用 RAG？** 大模型不知道这门课的课件内容。RAG 先从课件里检索相关段落，再让模型只根据这些段落回答，所以回答能附上出处，也能在找不到资料时如实说明。

**Embedding 在哪里？** 在学生自己的电脑上。`backend/study/local_embeddings.py` 用 ONNX Runtime 在 CPU 上运行随包的 multilingual-e5-small，把课件段落和问题都变成 384 维向量，向量缓存在本机 SQLite。也可以在设置中改用通义千问的云端嵌入。

**资料发给谁？** 提问时，问题和检索到的少量片段会发给学生自己选择的聊天服务商（通义千问、DeepSeek 或 NewAPI 中转）。完整课件、索引、学校密码和 API Key 不会上传。选择云端嵌入时，段落文本也会发给通义千问。

**贡献在哪里？** 限定课程与周范围的检索；拒绝模型编造引用的校验；学校同步到问答的完整链路；本地离线嵌入；一个压缩包解压即用。【待填写：哪些部分由团队自己完成，哪些复用了已有模块（见 `backend/vendor/provenance.json`）】
