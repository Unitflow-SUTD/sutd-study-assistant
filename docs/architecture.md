# 架构说明 / Architecture

本文描述 **0.7.0 源码中的实际结构**（2026-11-30）。0.7.0 还没有在 Windows 上完成验收，见 [发布候选记录](releases/rc.md#实际检查结果)；下文说的是代码怎么组织，不代表每条路径都已实测。10 月的目标架构曾计划复用 AnythingLLM，实际没有采用，原因和对比见 [ADR 0001](decisions/0001-retrieval-engine.md)。

## 整体结构

```mermaid
flowchart TB
    Student[学生 / Student] --> UI[界面：React 打包产物 dist/]
    UI -->|IPC 白名单| Shell[Electron 主进程 electron/main.cjs]
    Shell -->|启动并持有随机 token| API[本地 FastAPI 后端 backend/server.py<br/>只监听 127.0.0.1]
    Shell --> Login[学校登录窗口 / Outlook 窗口<br/>需要 Microsoft Edge]

    API --> Sync[课程同步 vendor/unitflow<br/>eDimension 扫描与下载]
    API --> OTP[验证码 vendor/unitflow_otp<br/>TOTP 计算，密钥用 Windows DPAPI 加密]
    API --> Mail[邮件助手 vendor/mail_assistant<br/>邮件同步与待办]
    API --> Study[学习空间 backend/study]

    Sync --> Files[本机课程文件夹<br/>按课程 / 周归档]
    Student -->|添加已有文件夹| Files
    Files --> Parse[解析：PDF / PPTX / DOCX / TXT / MD]
    Parse --> Index[检索：关键词 + 向量<br/>embedding-index.sqlite3]
    Index --> Embed[本地嵌入模型 multilingual-e5-small<br/>ONNX，CPU，离线]
    Index -.可选.-> CloudEmbed[通义千问 text-embedding-v4]
    Study --> Index
    Study -->|问题与检索到的片段| Chat[用户配置的聊天 API<br/>通义千问 / DeepSeek / NewAPI]
    Study -->|回答与引用| UI
    UI -->|点击引用| Preview[打开原页 / 页面预览]
```

**三层分工：**

| 层 | 位置 | 负责什么 |
|---|---|---|
| 界面 | `dist/`（打包产物；TypeScript 源码尚未入库） | 课程、资料、问答、设置、邮件等页面 |
| 桌面外壳 | `electron/` | 窗口与托盘；启动后端；只把白名单内的接口转给后端；学校登录和 Outlook 页面 |
| 本地后端 | `backend/` | 所有业务逻辑：同步、索引、检索、调用模型、保存设置 |

界面不能直接访问后端：每个请求都经过 `electron/main.cjs` 中的接口白名单，后端只接受带本次启动随机 token 的请求。

## 一次问答经过哪些步骤

```mermaid
sequenceDiagram
    participant U as 学生
    participant C as 界面 + Electron
    participant S as 学习空间 backend/study
    participant I as 本地索引
    participant M as 聊天模型 API
    U->>C: 选择课程、周范围和学习任务，提问
    C->>S: /api/study/ask/start
    S->>I: 在所选资料范围内检索（关键词 + 向量）
    I-->>S: 相关段落与页码 / 段落位置
    S->>M: 问题、段落（带编号 ref）、回答规则、检索工具
    M-->>S: 可再调用 search_materials / read_section 补读
    M-->>S: JSON：answer + citations（ref 编号）
    S->>S: 校验每个引用都来自本次实际读过的段落
    S-->>C: 回答与可打开的引用
    C-->>U: 显示回答；点击引用打开原页
```

关键设计：

- **限定范围**：只在本次会话选中的课程和周范围内检索（`backend/study/workspace_roots.py`、`guided.py`）。
- **模型可以主动补读**：模型拿到 `search_materials` 和 `read_section` 两个工具，最多 4 轮检索（`backend/study/model.py`）。
- **引用必须可验证**：模型只能引用本次请求中真正发给它的段落编号；引用了没读过的段落、编号不存在或格式错误时，后端拒绝这条回答并要求模型修正一次（`StudyCitationError`）。
- **课件与通用知识分开标注**：只用通用知识回答时必须明确说明，且引用为空。
- **检索分数不等于正确性**：引用只说明"这段原文被用作依据"，是否真的支持结论仍需评估（W6 评价任务）。

## 模块与技术选择

| 模块 | 实际实现 | 主要文件 |
|---|---|---|
| 桌面外壳 | Electron 45.3.1，`contextIsolation` + `sandbox` | `electron/main.cjs`、`preload.cjs` |
| 后端 | Python 3.12 + FastAPI + uvicorn，只监听本机 | `backend/server.py` |
| 课程同步 | 自有 eDimension 适配器（Playwright 驱动登录），按课程 / 周归档，支持中断后继续 | `backend/vendor/unitflow/adapters/edimension/` |
| 学校登录 | Edge 登录窗口 + 本地 TOTP 验证码 | `electron/school-page.cjs`、`backend/vendor/unitflow_otp/` |
| 文档解析 | pypdf（PDF）、自写 OOXML 解析（PPTX / DOCX）、纯文本 | `backend/study/library.py`、`backend/assistant/materials.py` |
| 检索 | 关键词打分 + 向量相似度；向量按内容哈希缓存在 SQLite | `backend/study/semantic.py` |
| 嵌入模型 | 默认本地 `multilingual-e5-small`（INT8 ONNX，384 维，CPU）；可改为通义千问云端嵌入或关闭 | `backend/study/local_embeddings.py`、`assets/embeddings/manifest.json` |
| 聊天模型 | 用户自带 API Key：通义千问（DashScope 国际站）、DeepSeek、NewAPI 中转 | `backend/study/model.py` |
| 密钥保存 | Windows DPAPI 加密后存本机，不进源码和日志 | `backend/vendor/unitflow_otp/vault.py` |
| 邮件助手 | Outlook 网页 DOM 读取 + 本地待办整理 | `electron/mail-browser.cjs`、`backend/vendor/mail_assistant/` |

`backend/vendor/` 中的三个模块复制自团队的其他仓库，来源和每个文件的 SHA-256 记录在 `backend/vendor/provenance.json`。

## 数据流与边界

| 数据 | 保存位置 | 是否离开本机 |
|---|---|---|
| 课程文件 | 学生选择的本机文件夹 | 否 |
| 索引与向量缓存 | `%LOCALAPPDATA%\Unitflow` | 否（选择云端嵌入时，段落文本会发给通义千问） |
| 提问与检索到的段落 | 发送请求时临时组装 | **是**，发给用户选择的聊天服务商 |
| API Key、学校密码、TOTP 密钥 | `%LOCALAPPDATA%\Unitflow`，DPAPI 加密 | 只发给对应服务 |
| 模型权重 | 随发布 ZIP，不进 Git | 否 |

## 已知限制

- 只支持 Windows x64：密钥保存依赖 Windows DPAPI，后端启动路径也按 Windows 编写。
- 前端 TypeScript 源码尚未入库，目前无法从仓库重新构建。
- 扫描件 PDF 没有 OCR；图片中的内容需要另外配置支持图片的模型。
- 按原样预览 PPT 需要桌面版 PowerPoint。

## 技术汇报时能解释的贡献

限定课程与周范围的检索、可验证的引用（拒绝模型编造引用）、本地离线嵌入、学校同步到问答的完整链路、本机加密保存密钥。每一项都需要用实际运行记录和评价结果证明，目前还是代码层面的设计。
