# 架构概念 / Architecture concept

这是原概念方案中的技术候选，尚未实现。当前完整产品需求见[需求草稿](requirements/PRD.zh-CN.md)；需求确认后将重新完善技术文档，图中组件不构成已批准的实现约束。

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
