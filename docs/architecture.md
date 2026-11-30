# Unitflow 架构摘要

当前技术基线为 **2026-10-16 详细技术设计 v0.1**，见[中英文完整文档](technical/README.md)和[技术决策记录](decisions/README.md)。应用尚未在本仓库实现，Windows 打包、SUTD 授权和实际检索效果仍待验证。

主方案：Electron 与 React TypeScript 客户端，通过受限 preload IPC 调用主进程，再由主进程通过受保护的 loopback HTTP JSON 和 SSE 调用 Python FastAPI。SQLite 保存业务记录，FastEmbed CPU 与 NumPy 组织轻量 RAG。用户自带模型 API，AnythingLLM 保留为可选适配器或对照。

资料版本、来源、知识点和学习记录由后端管理。学习内容按需生成并保存；Outlook 受限时允许导入，候选安排经学生核对进入内置日历，支持 ICS 导出。关闭窗口留托盘，明确退出停止后台。未来云端需要重新设计身份、隔离、存储和本机来源连接，不能仅更换地址。

完整框架理由见技术正文第 3 节，接口与三类业务示例见第 7 至第 9 节，云端演进见第 14 节。需求基线仍见[产品需求](requirements/README.md)，未确认产品 P 细则不自动冻结。

## 早期概念记录

以下保留原概念方案作为历史背景，其中 AnythingLLM 主引擎和初期验证安排已由上述技术基线补充。后续实现以详细技术文档和新的决策记录为准。

```mermaid
flowchart TB
    Student[学生 / Student] --> Client[Windows 客户端：课程、导入、问答、来源]
    Client --> Local[本地协调层：状态与服务管理]
    Local --> Sync[eDimension 同步适配器]
    Student -->|交互登录与 MFA| Sync
    Sync --> Files[私有课程文件目录]
    Client -->|手动导入| Files
    Files --> Prep[解析与元数据：文档、课程、页码或位置]
    Prep --> Engine[AnythingLLM 开源核心 / 本地 API]
    Engine --> Embedding[Embedding 模型：优先本地]
    Embedding --> Vector[本地向量索引]
    Engine --> Vector
    Engine -->|问题与检索到的片段| Cloud[用户配置的模型 API]
    Engine -.可选.-> LocalLLM[本地聊天模型]
    Engine -->|回答与引用| Client
    Client -->|验证位置后打开| Files
```

## 一次问答经过哪些步骤

```mermaid
sequenceDiagram
    participant U as 学生
    participant C as 客户端
    participant E as 检索引擎
    participant V as 本地索引
    participant M as 聊天模型 API
    U->>C: 选择课程并提问
    C->>E: 问题、课程范围、回答模式
    E->>V: 用问题向量检索相关片段
    V-->>E: 片段与来源元数据
    E->>M: 问题、证据片段和回答规则
    M-->>E: 回答
    E-->>C: 回答、引用及证据状态
    C-->>U: 展示回答与可打开的来源
```

检索分数不等于事实正确性。引用需要验证它是否真的支持相应结论。没有合适材料时，界面要明确提示；通用知识解释单独标注。

## 模块边界与初期选择

| 模块 | 初期选择 | 第一周要弄清楚 |
|---|---|---|
| 桌面界面 | Electron + Web UI 为候选 | 安装体积、进程隔离、文件访问和学习成本 |
| 同步 | 复用 Python + Playwright 原型 | 人工 SSO/MFA、下载去重、可重试、课程选择 |
| RAG | AnythingLLM 核心/API | 上传、索引状态、限定工作区问答、引用字段、分发许可 |
| Chat LLM | 用户自己的 API，DeepSeek 候选 | 具体模型和 API 兼容、失败提示、请求超时和花费 |
| Embedding | 与聊天模型分开，优先本地 | 当前 Ollama embedding 依赖，是否有更易打包的替代 |
| 状态与文件 | 本机目录和少量结构化元数据 | 如何判断同步/解析/索引完成，如何追踪来源 |

## 第一周应尽早回答的疑问

1. AnythingLLM 核心能否作为客户端管理的本地服务独立分发，授权条款和依赖是什么？不能直接假设其现有桌面版可作为自己的产品重打包。
2. 云端聊天 API 与本地 embedding 能否稳定组合？使用本地 embedding 不意味着必须使用本地聊天模型。
3. 上传和索引状态怎样通过公开接口确认？减少对内部数据库结构的依赖。
4. API 返回的来源是否足以定位 PDF 页码、PPTX 幻灯片、DOCX 位置？无法可靠定位时显示文档级来源并说明限制。
5. 既有同步原型怎样清理真实密钥、登录状态、个人路径与课程数据？

## 数据流与边界

课程文件和向量索引默认保存在本机。调用云端模型时，问题及检索片段会发送给用户选择的提供商；发送范围和提供商应能在产品说明中看见。BYOK 密钥保存在操作系统凭据存储或经过验证的安全方案中，不能放在源码、前端日志或仓库中。

## 技术汇报时能解释的贡献

复用引擎的边界、课程同步与索引状态、统一学生流程、可追踪的来源，以及用对照流程评价实际效果。需要用具体实现和实际记录证明每项贡献。

完整双语初稿见 [proposals](proposals/)。选型确认后新增短决策记录，写清“问题、候选、选择、证据、限制”。
