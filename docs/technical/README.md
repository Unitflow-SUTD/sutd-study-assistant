# Unitflow 技术文档

当前版本 **v0.1 · 2026-10-16**。依据产品需求 v0.2 和团队随后确认的技术共识编写。文档按模块组织，适合开发与导师汇报，不按开发周次划分。

当前模块实现及调用方式统一见 [eDimension 后端指南](../../services/backend/README.md)，使用及试用步骤见[下载指南](../downloader/USER_GUIDE.md)和[测试指南](../downloader/TESTING.md)。下面的 v0.1 设计与 Word 文件保留原日期；当前实现及尚未验证的事项以模块指南和实际验收记录为准。

实际检查证据：[2026-10-18 真实学校登录与抽样下载验证](verification/2026-10-18-edimension-live.md)。

最新发布模块 0.3.2：[英文便携版验收](verification/2026-10-19-edimension-v0.3.2-english.md)。旧版封装记录可从 Git 历史和原发布标签查看，不在当前目录重复保留。

已暂停自动跟进的会话实验：[失效定位、空闲时长与关闭/重启对照](verification/2026-10-18-session-duration-protocol.md)。

| 语言 | Word | Markdown |
|---|---|---|
| 中文 | [完整技术文档](Unitflow详细技术文档_中文版_v0.1.docx) | [中文技术设计](Technical_Design.zh-CN.md) |
| English | [Detailed technical design](Unitflow_Detailed_Technical_Design_EN_v0.1.docx) | [English source](Technical_Design.en.md) |

## 推荐技术基线

- Electron、React、TypeScript：Windows 客户端、页面与桌面交互。
- Python、FastAPI、Pydantic：本机业务接口与现有同步器复用。
- SQLite、NumPy、FastEmbed、ONNX Runtime CPU：业务记录与轻量检索。
- MSAL Node、Microsoft Graph：学校允许时委托读取 Outlook 邮件。
- Electron Forge 与 PyInstaller：单安装器目标，具体分发待验证。

完整文档包含框架比较、前后端边界、21 个主要接口、三组业务示例、数据模型、任务恢复、学校信息与 ICS、安全、安装、云端演进、评估设计及汇报解释。六张图对应架构、资料流水线、学习时序、实体关系、任务状态与云端演进。

## 已确认与待验证

第一版本地运行，目标只安装 Unitflow，允许首次准备检索模型。采用轻量 RAG 与按需生成缓存；AnythingLLM 保留为可选适配。内置日历加文件导出；关闭窗口留托盘，完全退出停止后台。Outlook 受限时允许临时导入，选定文本可发给用户自己的模型 API。

上述是目标与设计共识，不是软件已实现的声明。SUTD 授权、模型检索质量、解析可靠性、Windows 安装和性能仍需验证。产品需求中的其他 P 细则未自动冻结。

详见[技术决策记录](../decisions/README.md)、[产品需求](../requirements/README.md)和[架构摘要](../architecture.md)。

The complete bilingual design explains the framework choices, interface contracts, data model, long-running jobs and recovery, RAG, Outlook, internal calendar and ICS, packaging and cloud evolution. Runtime capabilities remain unverified; the document distinguishes confirmed design goals from implementation evidence.
