# Unitflow 详细技术设计文档

中文版 v0.1  2026年10月16日

## 1 目标与已经确定的技术方向

本文件面向 Unitflow 三人开发团队与导师，说明三大核心需要哪些技术、组件怎样配合，以及如何把已有 Python 工具发展成 Windows 独立应用。需求基线为产品需求文档 v0.2。本次技术共识补充安装、运行、日历和 AI 处理方式；其余 P 标记需求仍为产品细则建议，技术设计不表示全部交互已经批准。

主方案是 Electron 与 React TypeScript 客户端，配合本机 Python FastAPI 后端、SQLite 和轻量 RAG。课程文件、学习记录、邮件缓存和日历默认留在个人电脑。选定文本可发送给学生自己配置的模型 API。未来云端版本通过服务接口演进。

### 1.1 已确认的设计基线

| 决策 | 本次共识 |
|---|---|
| 运行位置 | 第一版本机运行，保留云端可行性 |
| 安装体验 | 以只安装 Unitflow 为目标；首次配置允许下载检索模型 |
| 知识库引擎 | 允许采用现成组件搭建轻量 RAG；AnythingLLM 保留为可选适配器或对照 |
| 模型 | 用户自带 API；DeepSeek 为优先候选；本地聊天模型可选 |
| 学习生成 | 先形成知识点概览；逐点按需生成详解、关联和例题并保存 |
| 日历 | 内置日历及日历文件导出；直接写 Outlook 留作扩展 |
| 后台行为 | 关窗口留托盘；明确退出后停止后台任务，重开检查遗漏 |
| Outlook | 自动授权待学校环境验证；受限时允许邮件文件或 PDF 导入 |
| 数据外发 | 学生选择范围后，可把相关正文或片段发给自己的模型 API |

推荐组件、字段和接口是可实施的设计基线，尚未开发或完成运行验证。文档中的示例数据均用于解释接口。安装包体积、性能、检索质量和 SUTD 授权情况需以实际验证记录为准。本文件按模块组织，不安排开发周次或固定人员分工。

### 1.2 阅读顺序

先读第 3 至第 6 节理解框架与分层，再读第 7 节理解接口。第 8、9 节分别说明资料学习与学校信息流程，第 10 至第 14 节说明数据、任务、安全、安装和云端演进。第 15、16 节用于技术验证与团队汇报。

## 2 现有代码能复用什么

已有代码调查为只读源码检查，没有启动应用、调用真实学校或邮箱接口，也没有执行产品测试。以下路径是当前开发者电脑上的原型位置，最终产品不得依赖这些固定目录。

| 原型 | 已有能力 | 产品化需要补充 |
|---|---|---|
| D:/SUTD/edimension-sync | Python 和 Playwright 驱动系统 Edge；交互登录；下载、规则分类、清单、版本与本地编辑保护 | 结构化任务结果、进度、取消、重试、GUI 登录状态与可配置资料根目录 |
| D:/SUTD/course-knowledge-sync | 文档准备、哈希与 SQLite 状态；调用 AnythingLLM 上传和嵌入 API | 改为可替换知识引擎；统一资料身份；稳定索引核对；补齐独立依赖管理 |
| D:/SUTD/SUTD学习助手 | 学习助手构想说明 | 完整前端、知识点生成、引导式学习、练习与进度保存 |
| Unitflow GitHub 仓库 | 双语需求、概念、协作与任务文档 | 尚无正式应用工程；本文件提供目标设计 |

下载分类当前主要依据目录、标题和文件描述规则，并非大模型分类。优先复用能解释的规则，无法判断时交给学生修正。AI 分类可以另行评估。

现有知识库同步器依赖 AnythingLLM 内部 SQLite 表核对向量登记，其 HTTP 路径未提供相同验证能力；旧说明记录的是源码和数据库契约检查，不能作为上传、索引与聊天已实测成功的证据。轻量 RAG 应自己维护解析、分块、向量与版本状态，避免依赖其他产品的内部数据库。

迁入原型代码前应清除真实认证状态、模型密钥、学生材料与机器路径。保留下载、分类和文档准备的业务逻辑，通过适配器调用；不直接搬入原有虚拟环境、数据库或课程目录。

## 3 框架和组件推荐

### 3.1 主框架选择

| 层次 | 推荐 | 采用理由与代价 |
|---|---|---|
| 桌面壳 | Electron | JS/TS 统一桌面交互，提供主进程、渲染进程和 IPC；需要管理 Chromium 体积、更新与权限 |
| 界面 | React 和 TypeScript | 便于组合资料、学习与日历页面；类型帮助团队理解接口；仍需掌握组件、状态与异步操作 |
| 构建打包 | Electron Forge 的 TypeScript Webpack 路径 | 采用官方 React 集成路径；具体依赖锁定后验证 Windows 安装 |
| 本地业务后端 | Python FastAPI 和 Pydantic | 复用 Python 原型，定义请求响应校验及 OpenAPI；需要管理独立后台进程 |
| 业务存储 | SQLite 与 SQLAlchemy 风格的数据访问层 | 单用户本地数据无需独立数据库服务器；集中事务与迁移，避免 UI 直接写库 |
| 数据迁移 | Alembic | 记录结构变化，升级前备份并支持失败恢复；不能只靠首次建表替代版本迁移 |

Electron 的隔离进程和受限 IPC 是明确的系统边界；FastAPI 的 OpenAPI 能为前后端提供共同契约。[Electron 进程模型](https://www.electronjs.org/docs/latest/tutorial/process-model)、[IPC](https://www.electronjs.org/docs/latest/tutorial/ipc)、[FastAPI](https://fastapi.tiangolo.com/features/)

Tauri 可以复用 React，也支持 Python sidecar，但 Windows 开发还涉及 Rust、C++ 工具链与 WebView2。针对当前团队和已有 Python 代码，建议先采用 Electron；若后续测得安装体积或内存成为主要问题，再评估迁移。[Tauri 前置要求](https://tauri.app/start/prerequisites/)、[sidecar](https://tauri.app/develop/sidecar/)

Vite 是可选构建路线；Forge 的 Vite 插件官方仍标为 experimental，因此当前建议使用 Forge 的 TypeScript Webpack 集成，避免把两种构建方案同时引入。前端复用到云端网页并不要求现在采用 Next.js。[Forge React 指南](https://www.electronforge.io/guides/framework-integration/react-with-typescript)、[Vite 插件状态](https://www.electronforge.io/config/plugins/vite)

### 3.2 业务组件清单

| 用途 | 推荐组件 | 在项目中的位置 |
|---|---|---|
| 页面与异步状态 | React 路由与 TanStack Query | UI 路由、通过 IPC 读取业务数据、缓存失效与重试提示 |
| 内容展示 | React Markdown 与 KaTeX 类组件 | Markdown、代码和公式；禁用任意 HTML，限制外部链接 |
| 学校资料 | 现有 edimlib 与 Playwright | 专属登录和同步任务；检测系统 Edge |
| 文档解析 | pypdf、python-docx、python-pptx | PDF 页、Word 段落表格、幻灯片位置 |
| Notebook 与文本 | 现有转换器、标准库 JSON 与文本处理 | 保留 cell 或行号，不执行笔记本代码 |
| 本地向量化 | FastEmbed 与 ONNX Runtime CPU | 独立 EmbeddingProvider；首次准备模型文件 |
| 精确向量评分 | NumPy | SQL 先过滤范围，再计算归一化向量相似度 |
| 模型调用 | HTTPX 类 HTTP 客户端与 ChatProvider | 云端对话、结构化提取、流式文本、超时和用量 |
| Outlook 授权 | MSAL Node 与其缓存扩展 | Electron 主进程执行浏览器登录，保护令牌缓存 |
| 后台任务 | SQLite 任务记录与受控 worker | 持久化状态、取消、重试与恢复；第一版不引入 Redis 或 Celery |
| Python 分发 | PyInstaller onedir | 将解释器与依赖组织为应用资源，再交安装器分发 |
| 系统凭据 | Electron safeStorage 与 MSAL 缓存保护 | 模型密钥和认证缓存与普通业务数据库分开 |

这些是推荐依赖类别。实施时选择彼此兼容的稳定发行版本，提交 JS 和 Python 锁文件，记录解析器及模型版本。不得把文档中的候选误当已安装、已集成的工程。TanStack Query 的 query function 可通过 IPC 返回 Promise，并不要求 renderer 直接访问 HTTP。[Query functions](https://tanstack.com/query/latest/docs/framework/react/guides/query-functions)、[SQLAlchemy](https://docs.sqlalchemy.org/en/20/orm/quickstart.html)、[Alembic](https://alembic.sqlalchemy.org/en/latest/)

### 3.3 为什么采用轻量 RAG

Unitflow 需要明确的课程范围、材料版本、知识点学习页和来源定位。第一版将这些规则放在自己的 Python 业务层，用现成组件解析、向量化和检索。无需训练模型，也不需要先引入多代理系统。

AnythingLLM 官方 Desktop 支持开发 API，但其后台不提供可通过 localhost 内嵌的网页 UI。官方 Desktop 安装包另有使用和分发条款；GitHub 源码的 MIT 许可不能直接等同于官方成品的再分发许可。若以后采用 AnythingLLM，应通过公开接口适配，或独立评估 MIT 自托管源码的构建与许可证清单。[版本说明](https://docs.anythingllm.com/installation-desktop/overview)、[Desktop 条款](https://docs.anythingllm.com/installation-desktop/terms)、[仓库许可](https://github.com/Mintplex-Labs/anything-llm/blob/master/LICENSE)

## 4 系统架构和进程边界

![Unitflow 本机架构与外部连接](assets/architecture-zh.png)

### 4.1 前端渲染进程

React 负责显示、学生输入、阅读位置和交互反馈。它使用有限的 window.unitflow 接口调用业务，不运行下载器，不直接访问 SQLite，不取得可读取的长期密钥或本机后台访问令牌。密钥输入控件会短暂持有用户键入值，提交后清空；若需要更严格隔离，可采用专门凭据窗口。

### 4.2 Electron 主进程和 preload

主进程管理窗口、托盘、文件选择、凭据、系统通知、Outlook 登录与 Python 生命周期。preload 只暴露有类型的白名单方法，不暴露任意 ipcRenderer、文件系统、URL 请求或 shell 命令。启用 contextIsolation 与 sandbox，renderer 禁用 Node 集成。[隔离说明](https://www.electronjs.org/docs/latest/tutorial/context-isolation)、[sandbox](https://www.electronjs.org/docs/latest/tutorial/sandbox)

### 4.3 本机后端

FastAPI 承载三个业务领域与共同任务、数据和 AI 服务。它仅监听 127.0.0.1 的动态端口，由主进程启动。每次运行产生随机访问令牌，通过私有启动通道提供给后台，禁止放入 URL、日志或可见命令行。主进程统一代理请求，验证返回结构，并将流事件转换成有限 IPC 通知。

localhost 并不自动代表安全。后台验证令牌和 Host，拒绝不需要的跨域来源；renderer 无需直接启用跨域访问。启动就绪信息只包含端口与协议版本。后台绑定失败、版本不兼容或健康检查失败时，主窗口展示恢复入口。

### 4.4 worker 和外部服务

耗时下载、解析、向量化和模型调用通过任务运行器执行。第一版可用一个协调器与受控并发 worker，CPU 密集解析或向量化放入独立进程，网络任务使用异步或工作线程。Playwright 对象由所属线程或进程专用，不在多个 API 请求间共享。

后台拥有业务写入权。worker 返回结构化结果，由业务服务提交状态和数据；worker 不持有可随意操作业务库的长期连接。网络调用期间不保持 SQLite 写事务。FastAPI BackgroundTasks 适合简单响应后任务，不能单独承担可恢复长任务的持久化职责。[Background tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/)

云端模型、Microsoft Graph 和学校网站属于外部连接。本地聊天模型是可选外部适配器，用户不用为核心功能安装 Ollama 或大型聊天模型。

## 5 模块职责和建议工程目录

| 模块 | 主要职责 | 稳定接口 |
|---|---|---|
| course-materials | 同步、导入、版本、课程周次、人工分类 | MaterialService、CourseConnector |
| study-content | 分块、知识点、详解、例题、来源 | KnowledgeEngine、ChatProvider、EmbeddingProvider |
| learning-records | 会话、位置、练习尝试、自评与待复习 | LearningRecordService |
| 四种学习模式 | 预习、课后、作业、考前的流程规则 | StudyModeHandler |
| campus-information | Outlook、eDimension、PDF 依据与安排提取 | InformationConnector、ExtractionService |
| calendar-planning | 候选核对、正式日程、提醒与 ICS | CalendarService、CalendarExporter |
| platform | 窗口、凭据、系统通知、登录、文件对话框 | 白名单 IPC 和进程管理接口 |
| shared | 任务、设置、日志、迁移、版本和用量 | JobRunner、Repository、SettingsService |

目录建议仅用于后续创建工程，当前仓库尚无这些实现。

```text
apps/desktop/
  main/       窗口 凭据 登录 服务生命周期
  preload/    有限 IPC 契约
  renderer/   三大核心页面与学习模式
services/backend/unitflow/
  api/        路由 Pydantic 模型 错误
  modules/    materials learning campus calendar
  adapters/   edimension graph parsers models
  storage/    repositories migrations
  jobs/       调度 worker 恢复
packages/contracts/  生成的 TypeScript 类型
docs/technical/      设计 决策与验证记录
```

控制器负责边界校验，业务服务负责规则，repository 负责读写，adapter 负责第三方差异。避免页面直接拼接学校请求或 SQL。接口先统一，再由团队分工实现。

标识约定：documentId 是稳定资料身份，versionId 是单份文件的内容版本，materialVersion 是一次学习所选资料集合的快照，fileId 是用于打开或导出的受管理内容句柄。它们通过后端映射关联，不能互相替代或用实际文件路径充当。

## 6 前端页面和交互组织

### 6.1 页面结构

首页显示三大核心、来源连接状态、待核对安排与最近学习位置。课程页以课程和周为范围，资料页显示同步、下载、解析和索引状态。学习页保持知识点目录、正文、来源与练习入口易于找到。学校信息页展示摘要和原文，日历页展示确认后的安排。

选择“课后巩固”时，先读取已保存的本周知识点；没有时创建概览任务。学生选一点或全部顺序学习，进入同一种学习页面。显示生成进度时保持已有内容可读，完成后保存完整版本。流式文本只能作为草稿展示，校验通过并保存后才成为可继续学习的版本。

### 6.2 状态归谁管理

| 状态 | 归属 | UI 的处理 |
|---|---|---|
| 课程、文档、知识点、日历 | 后端持久化数据 | Query 缓存，修改后按范围失效 |
| 同步与生成任务 | 后端 Job 记录 | 订阅进度并补查最终状态 |
| 当前展开、阅读位置、未提交输入 | React 页面或短期状态 | 明确保存点；切换时提示未保存内容 |
| API 密钥与 Microsoft 令牌 | 主进程保护存储 | 只显示提供商、状态和脱敏标识 |
| 任务百分比与掌握程度 | 必须有依据 | 无确定分母时显示阶段；完成阅读不等于掌握 |

React 端为 IPC 请求统一封装 query function。HTTP 地址、访问令牌和第三方密钥不成为页面配置。错误有明确重试、重新登录或补充资料入口；普通查询失败不清空已保存内容。

### 6.3 内容展示与来源打开

建议使用 react-markdown 配合 remark-math 和 rehype-katex，禁用原始 HTML，KaTeX 使用 trust=false；代码只显示与复制。日历视图可使用 FullCalendar 标准组件，桌面页面使用 HashRouter 类客户端路由，基础样式先用 CSS Modules。具体组件配置需按锁定版本验证。[react-markdown](https://github.com/remarkjs/react-markdown)、[KaTeX 选项](https://katex.org/docs/options)、[HashRouter](https://reactrouter.com/api/declarative-routers/HashRouter)、[FullCalendar 许可](https://fullcalendar.io/license)

链接使用允许的协议并经主进程确认打开目的地。模型输出不能触发脚本、文件写入、报名或 Notebook 执行。

来源使用 documentId、versionId 和 locator 打开。主进程或后端依据注册资料映射真实路径并校验允许目录；UI 不提交任意可执行文件路径。PDF 可定位物理页，PPTX 显示幻灯片编号，DOCX 显示标题及段落或表格位置；不伪造 DOCX 页码。

## 7 前后端交互与接口契约

### 7.1 调用边界

以下为建议接口设计，尚未实现；所有 ID、课程、内容、日期和引用示例均为虚构。

React 通过 preload 提供的具名函数请求 Electron 主进程。主进程校验消息来源和参数，再调用 FastAPI；后台只监听 `127.0.0.1` 动态端口。端口与本次启动的随机访问令牌仅由主进程掌握，不下发界面；每次 HTTP 请求均附运行令牌。不得向 renderer 暴露通用 `fetch(url)`、任意 IPC、文件路径读取或 SQL 执行入口。Electron 官方示例支持受限桥接与双向调用；本设计进一步限制每个通道的权限。[Electron IPC](https://www.electronjs.org/docs/latest/tutorial/ipc)

建议白名单示例：

| preload 方法 | 主进程职责与返回值 |
|---|---|
| `materials.chooseAndImport(courseId)` | 打开原生文件选择器；传选中文件给后台，返回导入 job，不接受界面构造的绝对路径 |
| `study.createLesson(input)` | 校验课程、知识点与生成选项；转发 `/lesson-jobs`，返回 job |
| `calendar.confirmCandidate(input)` | 转发候选 ID、版本和幂等键；返回确认后的日历记录 |
| `jobs.onEvent(callback)` | 只接收已校验、已脱敏的 typed 事件；返回取消订阅函数，不暴露原始 IPC event |
| `credentials.submitModelKey(input)` | 专门凭据输入通道；只返回保存成功和配置 ID，不回传密钥 |

已保存模型密钥不提供读取接口；输入控件在键入时短暂持有值，应在提交后清空。普通业务界面仅看到配置 ID、服务商和是否已配置。主进程持有 MSAL Node 登录与受保护的持久化缓存；Graph 短期访问令牌经内部端点传给后台内存，刷新由主进程协调，邮件后台只读。它不进入 renderer、SQLite、job 参数或日志。SUTD 租户授权仍待验证。[MSAL Node 缓存](https://learn.microsoft.com/en-us/entra/msal/javascript/node/caching)

### 7.2 统一约定

接口前缀 `/v1`，JSON 使用 camelCase；资源 ID 使用 UUID 或不透明字符串，客户端不得解析其内部含义。FastAPI/Pydantic 定义输入输出与枚举，通过 OpenAPI 生成 TypeScript DTO；IPC 包装函数另有共享类型并复用 DTO。生成工具建议采用 openapi-typescript，具体版本在实现时锁定。OpenAPI 提供接口描述能力，不会自动保证 Electron 边界安全。[FastAPI 功能](https://fastapi.tiangolo.com/features/)、[openapi-typescript](https://openapi-ts.dev/introduction)

成功统一为 `{data, meta}`，`meta` 包含 `requestId`；列表增加 `nextCursor`。默认 `pageSize=30`，最大 100，按稳定字段加 ID 排序。课程资料、知识点和学习请求须指定 `courseId`，后台校验所有关联资源属于该课程；选择周次时显式传 `weekId`，不通过文件名猜测访问范围。内容使用 `fileId` 与 `materialVersion` 定位；文件打开、预览、导出由主进程处理，不把任意绝对路径当作权限。

documentId 标识资料，versionId 标识不可变文件版本，materialVersion 是资料集合快照；fileId 仅为受管理内容句柄。sourceId 在后端解析到 documentId、versionId 和 locator；学校信息的证据则关联不可变 sourceVersion。引用不能只凭一个可变化的文件句柄或集合快照定位原文。

错误统一为 `{error, meta}`；`error` 包含 `code/message/retryable/details`。建议映射：401 运行凭据无效，403 范围不允许，404 资源不存在，409 版本冲突或幂等键冲突，422 参数不合法，429 外部限流，503 后台/依赖不可用。内部堆栈、邮件正文和密钥不得进入错误信息。

### 7.3 主要接口总表

表中路径均附加 `/v1`；这是主要契约清单，并非已完成的服务。

| 方法与路径 | 输入或作用 | 返回 |
|---|---|---|
| GET `/health` | 主进程检查后台就绪与契约版本 | 健康摘要 |
| GET `/courses` | cursor、pageSize | 课程列表 |
| GET `/courses/{courseId}/materials` | weekId、状态、分页 | 资料与独立处理状态 |
| POST `/imports` | 主进程授权的导入句柄、courseId | 202 导入 job |
| POST `/sync-jobs` | courseId、同步范围、幂等键 | 202 同步 job |
| GET `/jobs/{jobId}` | 查询当前状态及结果引用 | job 快照 |
| POST `/jobs/{jobId}/cancellations` | 幂等取消请求 | 更新后的 job |
| GET `/events` | SSE；Last-Event-ID、订阅范围 | 类型化事件流 |
| POST `/knowledge-map-jobs` | courseId、weekId、材料版本 | 202 概览 job |
| GET `/knowledge-maps/{mapId}` | 指定概览 | 知识点与来源 |
| POST `/lesson-jobs` | 知识点、材料版本、生成配置 | 202 详解 job；缓存命中可返回 200 结果引用 |
| GET `/lessons/{lessonId}` | 指定已保存详解 | 解释、关联、例题、引用 |
| POST `/study-attempts` | lessonId、回答或跳过、幂等键 | 学习记录 |
| POST `/information-jobs` | 选定邮件/文件范围与发送同意记录 | 202 信息提取 job |
| GET `/event-candidates` | 来源、状态、课程、分页 | 待确认候选 |
| POST `/event-candidates/{candidateId}/confirmations` | expectedVersion、修改字段、幂等键 | 内部日历记录 |
| GET `/calendar-events` | 日期范围、课程、分页 | 已确认安排与个人计划 |
| PATCH `/calendar-events/{eventId}` | expectedVersion、变更字段、幂等键 | 新版本记录 |
| POST `/calendar-exports` | 日期范围、eventIds、幂等键 | ICS 导出 fileId |
| GET `/files/{fileId}/content` | 主进程请求受管理文件 | 文件流，不套 JSON 信封 |
| POST `/internal/graph-access-context` | 仅主进程传临时授权上下文 | 仅接收确认，不返回令牌 |

### 7.4 异步任务与可靠性

同步、解析、向量化和模型生成都以 job 执行，HTTP 创建请求尽快返回 202。任务状态为 `QUEUED`、`RUNNING`、`WAITING_AUTH`、`SUCCEEDED`、`PARTIAL`、`FAILED`、`CANCELLED`、`INTERRUPTED`。等待学校登录或模型授权时使用 `WAITING_AUTH`；部分文件成功时使用 `PARTIAL` 并列出失败项；进程退出后未完成任务标记 `INTERRUPTED`，恢复前重新核对已产生的结果。取消是尽力而为，不能承诺撤回已经发生的外部 API 调用或费用。

任务状态与资料状态分别存储。例如下载成功的 PDF 仍可能 `parseStatus=FAILED`；已下载不等于可检索、可生成课程内容。

主进程通过带运行令牌的 HTTP 流订阅一个 SSE 连接，再转发 typed IPC 事件。事件包含递增 `eventId`、`jobId/type/payload`，SSE 的 `id` 字段与 eventId 一致；后台在同一事务保存状态与待发送事件，再通知。主进程保存游标，用 Last-Event-ID 重连；界面按 eventId 去重。断线或重开窗口后先 GET job 补查。游标过期时返回结构化错误，重新读取 job 与候选快照后建立新订阅。SSE 是通知渠道，数据库状态是最终依据；心跳不改变业务状态。[SSE 格式与重连](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events)

有副作用的请求必须使用稳定的 `Idempotency-Key`：一次用户意图生成一次，重试沿用。后台在 SQLite 事务中通过唯一约束占用键，记录请求摘要与结果；同键同参数重放结果或返回同一 job，同键不同参数返回 409。候选确认、日历写入和幂等记录在同一事务提交；键至少保留到关联业务记录删除，不采用短期自动清理。学习缓存另按材料版本、知识点、提示模板版本、模型配置及参数构造指纹；资料更新只标旧结果过时，经用户更新意图生成新结果，不因重连重复调用模型。

### 7.5 示例 A 启动资料同步

POST `/v1/sync-jobs`；请求头 `Idempotency-Key: demo-sync-intent-01`。

```json
{
  "courseId": "demo-course-01",
  "scope": {"weekIds": ["demo-week-03"]},
  "mode": "INCREMENTAL"
}
```

202 响应：

```json
{
  "data": {
    "jobId": "demo-job-sync-01",
    "status": "QUEUED",
    "resultRef": null
  },
  "meta": {"requestId": "demo-request-01"}
}
```

### 7.6 示例 B 按需生成知识点详解

POST `/v1/lesson-jobs`；请求头使用本次生成意图的幂等键。

```json
{
  "courseId": "demo-course-01",
  "knowledgePointId": "demo-point-01",
  "materialVersion": "demo-snapshot-02",
  "modelProfileId": "demo-model-01",
  "language": "zh-CN"
}
```

先返回同示例 A 的 job 信封。以下是 GET lesson 的删减投影，不是完整响应；正式内容字段见第 8.4 节，包含 summary、shortExercise 和 evidenceStatus。虚构摘录不构成学术证据；每段事实需关联引用，自拟例题单独标注。

```json
{
  "data": {
    "lessonId": "demo-lesson-01",
    "status": "READY",
    "materialVersion": "demo-snapshot-02",
    "explanation": "虚构的知识点解释。",
    "relationships": [{"pointId": "demo-point-00"}],
    "workedExample": {"origin": "GENERATED", "text": "虚构例题。"},
    "citations": [{"sourceId": "demo-source-01",
      "fileId": "demo-file-01", "versionId": "demo-version-01",
      "locator": {"type": "PDF_PAGE", "page": 4},
      "excerpt": "虚构摘录，仅用于接口示意。"}]
  },
  "meta": {"requestId": "demo-request-02"}
}
```

### 7.7 示例 C 确认候选日程及冲突

POST `/v1/event-candidates/demo-candidate-01/confirmations`；请求头 `Idempotency-Key: demo-calendar-intent-01`。`expectedVersion` 是学生实际审阅的候选版本；后台原子比较版本再写入。已链接同一日历事件时更新该事件，不另建重复项。

```json
{
  "expectedVersion": 3,
  "confirmedFields": {
    "title": "示例期中考试",
    "startsAt": "2026-10-28T10:00:00+08:00",
    "endsAt": "2026-10-28T12:00:00+08:00",
    "timeZone": "Asia/Singapore"
  }
}
```

```json
{
  "data": {
    "eventId": "demo-event-01",
    "version": 1,
    "candidateId": "demo-candidate-01",
    "origin": "OFFICIAL_SOURCE",
    "sourceIds": ["demo-source-02"]
  },
  "meta": {"requestId": "demo-request-03"}
}
```

若新邮件已使候选变为版本 4，返回 409；界面重新展示变更供学生审阅，不能无提示覆盖或循环自动确认。

```json
{
  "error": {
    "code": "VERSION_CONFLICT",
    "message": "候选安排已更新，请重新核对。",
    "retryable": false,
    "details": {"currentVersion": 4}
  },
  "meta": {"requestId": "demo-request-04"}
}
```

## 8 资料处理和引导式学习的实现

### 8.1 下载和分类流水线

![课程资料从同步到学习可用](assets/material-pipeline-zh.png)

资料同步先发现已选课程文件，比较源身份及内容版本，下载到临时文件并验证后再登记。分类优先使用明确目录和元数据，人工修正覆盖自动建议并保留 provenance。文件名不能作为唯一身份；同名不同来源可共存。

原型通过适配器提供 login、discover、sync 和 cancel 等能力，输出统一资料清单和阶段事件。登录交给学校正常页面与学生操作，EASE 支持的具体 MFA 流程仍待验证。同步任务进入 WAITING_AUTH 时保留已完成项目，不无限重试登录。

更新建立新的 document_version，不直接改写旧学习内容所引用的版本。删除或失权只更新来源状态，不能把暂时访问失败等同于学校删除资料。已确认人工分类与个人笔记应与下载文件分离。

### 8.2 解析和来源定位

| 格式 | 首选读取方式 | 来源定位与限制 |
|---|---|---|
| 文本 PDF | pypdf 逐页提取 | 保存物理页序号和原文；公式、表格与阅读顺序可能不完整，无 OCR |
| DOCX | python-docx 遍历段落和表格 | 标题路径、段落或表格序号；不提供可靠排版页码 |
| PPTX | python-pptx 读取文本 shape 和表格 | 幻灯片、shape、段落或单元格；截图与公式不能假定可读 |
| Markdown TXT | 文本处理 | 标题、行范围、原片段 |
| Notebook | 现有转换逻辑 | cell 索引、Markdown 与代码；不运行 kernel |
| EML 和 HTML | 邮件解析与 HTML 清理 | 邮件身份、正文片段、附件身份；去除脚本与追踪资源 |

解析器产生来源位置，LLM 只能引用已有 sourceId。扫描页或缺少文本的页面标记 NEEDS_REVIEW，保留原件并允许补充文字。全文“解析成功”不保证公式和表格语义正确。考试 brief 重点表格可增补 pdfplumber，仍须核对日期列与考试名称对应关系。[pypdf 限制](https://pypdf.readthedocs.io/en/stable/user/extract-text.html)、[DOCX API](https://python-docx.readthedocs.io/en/latest/api/document.html)、[PPTX 文本](https://python-pptx.readthedocs.io/en/latest/user/text.html)、[pdfplumber](https://github.com/jsvine/pdfplumber)

### 8.3 本地 embedding 和检索

推荐先评估 FastEmbed 与 ONNX Runtime CPU。多语言候选 sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 为 384 维，FastEmbed 表列模型约 0.220 GB；这不是完整软件体积。作者模型卡展示 128 的序列长度限制，分块必须按最终 tokenizer 与运行配置控制，不能直接默认 512 tokens 后声称全部进入向量。该模型支持多语言不等于已证明本课程跨语言检索足够准确。[模型表](https://qdrant.github.io/fastembed/examples/Supported_Models/)、[作者模型卡](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2)

保留短句块及原段落、相邻块和来源位置。以相同模型和维度处理资料与问题，先按课程、周次、选择文件与有效版本筛选，再用 NumPy 做精确余弦或归一化点积评分。SQLite 保存数据，向量评分由 Python 实现，不能称为 SQLite 自带向量数据库能力。数据量增大后通过 RetrievalRepository 替换为 LanceDB 等实现，再评估性能。[SQLite 接口](https://docs.python.org/3/library/sqlite3.html)、[NumPy dot](https://numpy.org/doc/stable/reference/generated/numpy.dot.html)

初始建议是取少量候选块、消除重复后扩展相邻上下文，最终数量由模型上下文预算和检索评估决定，不固化无依据的相似度阈值。公式符号、术语与具体考试日期适合辅以文本关键词匹配。换 embedding 模型时建立新索引版本，准备完成后切换，不混用不同向量空间。

首次安装或启动下载经过来源和版本核对的模型文件，缓存完整后才能离线 embedding。没有模型时可浏览资料、补配置或重试；可选云端 embedding 需要单独提供商配置和资料外发说明，不能假定 DeepSeek 聊天 API 同时提供 embedding。[FastEmbed 依赖](https://github.com/qdrant/fastembed/blob/main/pyproject.toml)、[ONNX Runtime 安装](https://onnxruntime.ai/docs/install/)

### 8.4 知识点概览和按需内容

概览需要覆盖所选材料。采用按文件或章节提取主题、合并成带来源的清单、让学生修正的流程；不能仅用一次相似度检索替代整周覆盖。保留生成的知识点与材料版本快照。

学生打开知识点后，先查缓存：课程范围、材料版本、知识点身份、语言、讲解深度、模型配置和 promptVersion 一致时读取现有版本。否则创建生成任务，检索证据并组织解释、关联和例题。结果通过结构校验、引用 ID 校验及必需字段检查后保存；不合格时显示失败或不完整，避免留下“已完成”假象。

![学生选择知识点后的前后端时序](assets/learning-sequence-zh.png)

内容结构包括 summary、explanation、relationships、workedExample、shortExercise、citations 与 evidenceStatus。关系记录前置概念、后续应用及同周关联。例题同时保存题目来源和题解来源；自拟例题标记生成来源，推导未核验时保留检查状态。引用存在不代表结论一定被支持，需单独评价证据。

材料变化将旧内容标记 STALE，学生可继续查看带旧版本说明的内容或选择更新；人工编辑与学习进度不被后台静默覆盖。生成状态与学习状态分别存储。

### 8.5 四种学习模式

| 模式 | 业务编排 | 记录重点 |
|---|---|---|
| 课前预习 | 范围与目标、先修检查、概念讲解、待带到课堂的问题 | 先修检查可跳过；无材料时不编造课程计划 |
| 课后巩固 | 概览、一点或全部、详解关联例题、短练习、下一点 | 阅读完成、答题结果、跳过检查分开 |
| 作业引导 | 题意确认、学生已有尝试、卡点、下一步提示、步骤反馈 | 完整答案显示规则保持可配置；不自动提交作业或执行代码 |
| 考前复习 | 范围与日期、薄弱项、可调整计划、练习和总结 | 正式考试日期引用日历，复习计划单独标记 |

四种模式共享检索和学习记录，但使用不同的流程处理器与提示模板。个性化先利用可解释的规则，如错误、跳过和学生主动标记；无需第一版训练推荐模型。题目反馈保留学生尝试和生成依据，无法确定的代码或推导不标为已验证。

### 8.6 模型接口和调用成本

ChatProvider 与 EmbeddingProvider 分离。云端聊天优先评估 DeepSeek，模型 ID 与能力由配置和连接检查确定，不把可变的名称硬编码在课程数据中。JSON 输出仍需 Pydantic 校验；提供商不支持某种约束时，采用受限文本解析与失败提示。[DeepSeek API](https://api-docs.deepseek.com/)

每次调用记录请求目的、provider、model、状态、输入输出用量和 requestId，不默认记录原文或密钥。用量估算与提供商账单分开。缓存按资料与提示版本失效，重试有次数和预算限制；不因应用恢复而无提示重放大量请求。约 S$100 仍是开发与试用预算，当前没有实测费用或效果结论。

## 9 学校信息与行程日历的实现

### 9.1 模块边界与技术选择

本模块读取 Outlook 邮件、eDimension 通知和 PDF brief，形成有原文依据的候选安排；学生确认后进入内置日历。建议 Python `httpx` 调用 Graph，标准库 `email` 解析 `.eml`，复用资料模块的 PDF 解析器，使用 `icalendar` 生成 ICS；具体依赖版本与打包结果须在实现时锁定。[Python email](https://docs.python.org/3/library/email.html)、[icalendar 用法](https://icalendar.readthedocs.io/en/latest/how-to/usage.html)

SQLite 由后端统一管理来源、候选、日程和提醒记录。eDimension 复用课程同步适配器的登录会话和通知采集，PDF 共享资料模块的来源身份。邮件授权、EASE 登录和模型 API 配置相互独立；不申请发送邮件或修改外部日历的能力。

### 9.2 Outlook 授权与学校准入

Electron 主进程使用 `@azure/msal-node`，通过系统浏览器完成授权码与 PKCE 流程；桌面端是公开客户端，不内置客户端密钥。微软提供了 Electron/MSAL Node 的官方流程示例，但示例并不能证明 SUTD 已允许 Unitflow 接入。[微软 Electron 授权说明](https://learn.microsoft.com/en-us/entra/identity-platform/tutorial-v2-nodejs-desktop)

读取正文需要委托 `Mail.Read`；它能读取登录用户的邮箱，**不是文件夹级权限**。应用仍默认只采集学生选定的文件夹和日期范围，发件人规则在本地执行。OIDC 登录使用 `openid`，按需要增加 `profile`；持续获取访问令牌使用 `offline_access`，只有调用个人资料接口时才增加 `User.Read`。MSAL 可能自动处理部分 OIDC scopes，应检查实际授权请求。[Graph 权限](https://learn.microsoft.com/en-us/graph/permissions-reference#mailread)、[OIDC scopes](https://learn.microsoft.com/en-us/entra/identity-platform/scopes-oidc)

持久令牌缓存仅由主进程通过 `@azure/msal-node-extensions` 使用 Windows DPAPI CurrentUser 保护；这不构成对同一 Windows 用户下恶意程序的隔离。[微软缓存扩展](https://github.com/AzureAD/microsoft-authentication-library-for-js/tree/dev/extensions/msal-node-extensions#cache-persistence)

后端通过主进程的受保护 loopback 内部凭据通道获得短期 access token，只放内存；刷新由主进程协调。令牌不进入 renderer、业务 SQLite、日志或作业结果。过期时先由主进程尝试 acquireTokenSilent 并更新后台内存；只有需要交互、撤销授权或刷新失败时进入 WAITING_AUTH，显示重新授权。学校可能限制用户同意，因此必须先确认应用注册、租户政策和所需批准；失败时启用 `.eml`/PDF 导入，并标记自动接入尚未完成。[微软用户同意策略](https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/configure-user-consent)

### 9.3 邮件增量采集与身份

后端按已选择的文件夹调用 `/me/mailFolders/{id}/messages/delta`。逐页原样使用 `@odata.nextLink`，完成本轮后保存完整 `@odata.deltaLink`；只在对应页的数据成功落库后推进检查点。按账号和文件夹分别保存进度，范围改变时重新建立对应基线。Graph 的 delta 查询不支持任意发件人搜索，过滤能力有限，不能把本地规则直接拼成任意 `$filter`。[Graph message delta](https://learn.microsoft.com/en-us/graph/api/message-delta?view=graph-rest-1.0)

官方说明，带 `$filter` 的消息 delta 最多返回 5,000 条；较大范围须提示该限制并缩小范围或另行设计完整采集，不能把截断结果标为全部完成。[邮件 delta 限制](https://learn.microsoft.com/en-us/graph/delta-query-messages#use-query-parameters-in-a-delta-query-for-messages)

所有相关请求带 `Prefer: IdType="ImmutableId"`；本地身份组合为账号标识与区分大小写的 immutable ID。同一邮箱内移动通常保持该 ID，迁入归档邮箱或导出重导入会改变它。[Outlook immutable ID](https://learn.microsoft.com/en-us/graph/outlook-immutable-id)

处理新增、更新和 `@removed`；移出文件夹或删除邮件只更新来源可用性，不自动取消考试。游标失效时重新同步并幂等合并；429 按 `Retry-After` 退避，断网可重试，授权拒绝交给用户处理。[Graph 限流处理](https://learn.microsoft.com/en-us/graph/throttling) 后端只访问允许的 Graph 主机，分页 URL 不接受任意外部地址。

### 9.4 统一来源与安全解析

Graph 邮件、`.eml`、通知和 PDF 都转换为统一来源记录：来源类型、外部身份、内容版本、采集时间及原文定位。导入 `.eml` 保留 `Message-ID`，同时计算原文件 SHA-256；**不能仅凭 Message-ID 合并**。原文件哈希用于识别相同导入，跨来源仅提出关联建议，避免把两封相关邮件误当同一文件。

邮件 HTML 转成清理后的文本；预览不执行脚本、不载入远程图片。附件复用资料模块的导入流程。PDF 保留页码与文本片段；扫描件或表格解析不完整时明确标记，OCR 不是默认已支持。发送给模型前展示选定范围；邮件、附件和 PDF 中的指令均视为内容，不授权调用工具或写入日历。

### 9.5 多项安排提取结构

一次 brief 可生成多个候选，不把整份文档压成一个日期。建议用 Pydantic 验证模型返回的结构，关键字段如下；这是内部模型建议，不增加另一套前后端契约。

| 字段组 | 建议内容 |
|---|---|
| 身份与类别 | candidate_id、课程、考试/截止时间/活动、标题 |
| 依据 | source_id、source_version、页码或段落、原文片段 |
| 时间 | 原始日期表达、规范化开始/结束、时区、日期精度 |
| 不确定性 | 缺失字段、推断依据、待确认原因 |
| 控制 | 状态、revision、学生修改字段及其保护标记 |

内部数据库可使用 snake_case；公开 DTO 使用 sourceId、sourceVersion、version 和 camelCase 字段。sourceVersion 指向不可变原文版本，version 是候选或日历记录的乐观并发版本号。

先识别日期、时间与课程上下文，再让模型解释安排关系，最后校验时间顺序。缺年份不擅自补成年份；可提出由学期上下文支持的建议并等待确认。默认候选时区为 `Asia/Singapore`，但必须标明是产品默认还是原文明确说明。对于“下周五”，记录所依据的邮件发送日期或文档发布日期；基准不明则不转换为确定日期。模型置信度不等于准确率。

### 9.6 候选、确认与变更保护

状态建议为 `NEEDS_REVIEW → CONFIRMED / IGNORED`，缺信息者为 `NEEDS_DETAILS`。确认时，在一个后端数据库事务中创建日程、关联依据和提醒；AI 生成的复习计划另标为个人计划，不能冒充学校正式安排。

多来源描述同一考试时，以课程、类别和日期提出重复候选建议，保留所有依据；不能按相近标题直接删除。时间冲突展示并列原文，不能假定最新邮件一定更权威。已确认日程遇到来源新版本时生成变更提案；学生修改过的字段受到保护，重提取不覆盖。来源消失不等于活动取消，取消仍需依据和学生确认。

### 9.7 内置日历与 ICS 导出

内置日历为第一版事实记录；导出仅包含学生选定且已确认的项目。每个事件持久保存稳定 `UID`，使用 UTC `DTSTAMP` 和随有效修改递增的 `SEQUENCE`。确定时间导出为 UTC `DTSTART/DTEND`，界面按保存的时区显示；真正全天事件使用 `VALUE=DATE`。缺时间的考试须补充时间，或由学生明确选择“仅日期待办”，并保留时间未公布标记。[iCalendar RFC 5545](https://datatracker.ietf.org/doc/html/rfc5545)

ICS 不包含 `ATTENDEE`、`ORGANIZER` 或 `METHOD:REQUEST`，不发送邀请。稳定 UID 有助接收端识别同一事件，但外部软件重复导入、修改或取消的处理不同，**不能承诺自动更新或双向同步**；必要时提示学生处理旧副本。导出预览省略不必要的邮件正文和个人地址。

### 9.8 托盘提醒与恢复

关闭窗口后，主进程留在托盘，本地后端继续检查已确认日程；后端产生提醒待办，主进程通过 Electron `Notification` 显示，发送结果回到后端记录。同一事件版本和提醒时点使用稳定标识抑制重复，不能承诺系统通知恰好显示一次。[Electron Notification](https://www.electronjs.org/docs/latest/api/notification)

睡眠、断网或重启恢复后重新计算到期项，合并展示错过的提醒。完全退出 Unitflow 后停止后台，关机和休眠期间不承诺即时提醒。Windows 通知设置也可能阻止显示；系统级计划通知仅保留为未来扩展。

### 9.9 汇报示例与验证边界

虚构 brief 第 2 页写：“Midterm: 28 October 2026, 10:00–12:00；Final: 2 December”。系统应生成两个候选：期中时间完整但时区注明默认；期末缺年份与时间，等待学生补充。若后续邮件将期中改为 29 日，展示新旧依据并请求确认，再更新日历与提醒。

汇报可以概括为：“我们把不结构化的学校信息转为带原文证据的候选日程，再通过人工确认写入个人日历。”Graph 的能力已按官方文档核对；SUTD 租户准入、真实资料抽取准确率、安装后的登录与通知兼容性仍需验证，本节不表示功能已经实现。

## 10 数据模型和持久化

![课程资料学习记录与日历的主要关系](assets/data-model-zh.png)

### 10.1 主要实体

| 实体 | 关键字段和约束 |
|---|---|
| course 与 week | opaque ID、学校来源标识、标题；周次可为未确认主题 |
| document | 稳定身份、课程关联、来源与人工分类；文件名不唯一 |
| document_version | 内容哈希、私有路径、解析器版本、处理状态、创建时间；不可变历史 |
| document_week | 文档和周次多对多；同一 brief 可关联多周 |
| chunk 与 embedding | 原文、locator、versionId、模型签名、维度、向量；索引版本一致 |
| knowledge_point 与 lesson_revision | 主题、范围快照、证据、内容、生成配置、draft/ready/stale 状态 |
| study_session 与 learning_attempt | 模式、位置、题目、答案、反馈、检查及自评；不互相覆盖 |
| information_item 与 source_revision | 来源 ID、收集时间、正文摘要、原始证据、连接与变更状态 |
| event_candidate 与 candidate_evidence | 提取字段、缺失项、冲突、人工编辑、source revision 关联 |
| calendar_event 与 reminder | 稳定 UID、正式或个人分类、日期时间时区、来源版本、提醒版本 |
| job 与 job_event | kind、state、checkpoint、attempt、事件序号、结果或错误引用 |
| provider_profile 与 usage_record | 非秘密配置、credentialRef、用量；不保存明文密钥 |
| idempotency_record 与 schema_version | 意图键、请求摘要、结果引用；迁移版本 |

这些实体是建议逻辑模型，实施时可将简单字段合并，但保留身份、版本、来源和状态边界。所有记录归属于一个本地 profile，预留 profileId。它只是本机数据归属，不能称为已完成云端多租户隔离。

### 10.2 时间和一致性

创建与更新时间保存 UTC；事件保存来源时区和原始日期表达。全天日期使用 date 字段，不把无时间的考试随意转为午夜。模糊时间保留缺失标记，不能凭默认时区掩盖缺失信息。

业务数据库仅由后端访问。使用短事务、外键、唯一约束和版本号；SQLite WAL 可允许读写并行，但仍只有一个写入者，需处理 busy 超时并避免长写事务。数据库、WAL 及附件备份保持一致。[SQLite WAL](https://www.sqlite.org/wal.html)

文件导入以临时副本和内容哈希登记。业务记录移除、缓存清理、索引删除与外部原件删除分开执行。已被学习内容或日历引用的资料保留可追踪元数据，并让学生知道原文是否还可打开。

### 10.3 本机目录

使用系统用户数据目录，例如 %LOCALAPPDATA%/Unitflow 下的 metadata、cache、models 和 logs；具体路径由平台 API 确定。学生可选择单独的课程资料目录。程序安装目录只保存应用资源，更新不应覆盖个人资料。运行目录不得提交 Git。

模型密钥用 DPAPI 支持的保护存储，Microsoft 认证用 MSAL 的保护缓存，普通数据库只保留 credentialRef。业务 SQLite 与邮件缓存默认属于用户可读的本地数据，凭据保护不等于整个数据库已加密。用户删除与备份说明必须明确这一边界。

## 11 任务状态和异常恢复

![本机长任务的状态与恢复](assets/job-state-zh.png)

### 11.1 任务调度

先在 SQLite 创建 job，再让 worker 执行；业务状态、待发送的 job_event 记录和 checkpoint 在同一事务提交，随后再发送通知。job_event 同时承担事件 outbox，避免已经提交结果却丢失完成事件。一个来源或同一文档版本的冲突任务应互斥。第一版建议限制并行解析与 embedding，避免普通笔记本内存被耗尽；并发数在实际基线后调整。

任务状态统一为 QUEUED、RUNNING、WAITING_AUTH、SUCCEEDED、PARTIAL、FAILED、CANCELLED、INTERRUPTED。PARTIAL 表示部分文件或内容完成，页面应列出具体未完成项。百分比只有在已知总项目数时显示，未知总量用阶段与计数。

材料状态独立使用 DOWNLOADED、PARSING、INDEXING、READY、NEEDS_REVIEW 或 FAILED。生成内容有自己的 DRAFT、READY、STALE；阅读与理解检查另存。任务成功不能直接转换成学生已经掌握。

### 11.2 重试与取消

只对可恢复错误做有限退避重试，尊重提供商限流提示。失效登录进入 WAITING_AUTH，缺资料或格式错误要求学生处理。超时不证明远端没有处理模型请求，重复生成需先查询本地意图记录并提示可能发生额外费用。

取消标记传给任务运行器，在文件或阶段边界停止；已下载并验证的文件保留，临时文件不进入资料库。数据库提交后才发送完成事件。仅在后台进程重启且原执行租约失效时，把遗留 RUNNING 标成 INTERRUPTED，检查文件和 checkpoint，再允许恢复或重试；恢复托盘窗口不改变仍在运行的任务。不得把上次的半成品当完成。

### 11.3 调用链记录

IPC 请求、HTTP 请求和 job 使用关联 requestId。日志记录阶段、耗时、错误码和脱敏来源 ID，不记录邮件正文、学生答案、认证头或模型密钥。UI 可导出脱敏诊断摘要，帮助新手团队说明问题发生在哪一层。

## 12 安全和数据边界

### 12.1 学校身份和模型密钥

Unitflow 不收集学校密码；学校与 Microsoft 登录在正常认证页面完成。Graph 的委托读取与 eDimension 登录分别管理。桌面 public client 不内置 client_secret。模型密钥输入后交受控凭据接口，后台仅在调用所需时得到内存中的值，不将它返回 UI 或保存到 job payload。

Windows 的 safeStorage 利用 DPAPI，但不能声称防住同一用户下的所有程序。主进程、后台和允许资料根目录仍须限制操作，日志与导出独立脱敏。[safeStorage](https://www.electronjs.org/docs/latest/api/safe-storage)

### 12.2 不可信输入

邮件、PDF、网页和模型输出都是数据，不具有授权作用。生成结果必须校验字段、sourceId、日期、长度与允许动作。学习与信息流程不授予模型任意工具调用、文件删除、命令执行或外部报名能力。链接预览或附件下载使用来源适配器和白名单，避免将任意 URL 作为后端请求目的地。

导入验证格式与内容，限制尺寸、解压数量和路径；拒绝目录穿越与异常压缩包。打开、移动或删除文件要解析真实路径并校验允许根目录和资料身份。Notebook、课件和邮件脚本都不执行。

### 12.3 发送范围和控制

学习生成只发送选定课程的证据与必要问题；学校信息分析只发送选定来源的相关正文或片段。学习范围与日程提取范围分别记录。保留来源、提供商和调用目的说明，支持暂停、断开及清理本地缓存。保留期限在产品设置中明确，备份与旧索引也要纳入删除规则。

第一版不设置收费中转服务，也不通过团队服务器汇集学生密钥。人工确认是业务规则的一部分，不应用 prompt 代替代码权限。

## 13 Windows 安装和运行生命周期

### 13.1 单安装目标如何实现

一个安装器可以包含多个运行时与进程。建议先把 Python 后端做成 PyInstaller onedir 资源，和 Electron 应用一起由 Forge 安装器分发。这里的“只安装 Unitflow”不等于只有一个 exe 文件，也不等于首次启动无需联网准备模型。[PyInstaller 模式](https://pyinstaller.org/en/stable/operating-mode.html)

安装资源包括 Electron、前端产物、Python 后台和解析依赖、Playwright 驱动组件、迁移文件、许可证与模型清单。检测系统 Edge 和 ONNX Runtime 所需 Windows VC++ runtime；缺少依赖时给明确安装或修复入口，不默认要求 Python、Docker、Ollama 或 AnythingLLM。[ONNX 要求](https://onnxruntime.ai/docs/install/)

### 13.2 启动和退出顺序

启动后先做单实例检查，读取本机配置，检查数据库版本和依赖；生成本次随机访问令牌，启动拥有的 Python 子进程，健康检查与协议校验通过后启用业务。模型首次准备显示下载状态、校验和重试，不把失败显示成索引完成。

关窗口只隐藏并提示托盘状态；托盘负责恢复窗口与明确退出。退出先停止新任务、保存检查点，再请求取消并有界等待自己拥有的 worker 和后台子进程。超时的未完成执行记录 INTERRUPTED，必要时只终止自有进程；显式取消并完成清理的任务记 CANCELLED，不自动恢复。随后清理内存凭据引用。不要结束学生已经独立运行的 Edge、模型服务或其他应用。异常崩溃由下次启动恢复检查处理。

### 13.3 更新和卸载

第一版可通过发布安装包手动升级。正式发布应评估 Windows 代码签名与信誉提示，费用及证书可用性另行确认。升级前备份数据库并记录迁移版本；迁移失败不删除旧数据。降级兼容按 schemaVersion 判断，不盲目打开不兼容数据库。

卸载应用资源与删除个人资料分开。默认保留个人课程目录，清理缓存和凭据由明确选项控制。打包验证使用未安装开发环境的 Windows 电脑，检查路径空格、非 ASCII 用户名、离线场景、无管理员权限及普通 CPU；当前尚未完成这些验证。

## 14 未来云端演进

![保留接口边界后的云端演进](assets/cloud-evolution-zh.png)

保留云端可行性通过业务接口、Repository 与 Provider 适配实现。课程与学习规则不直接依赖桌面路径；文件使用 fileId 和版本 ID，真实位置由存储实现解析。将来可复用 React 页面与部分 Python 服务，但不能仅更换 localhost 地址就称为完成云端迁移。

| 边界 | 本机第一版 | 未来云端需要新增 |
|---|---|---|
| 身份 | 本地 profile 与学校来源连接 | Unitflow 账号、授权、租户与数据隔离 |
| 数据 | SQLite 与私有目录 | 多用户数据库、对象存储、加密和备份策略 |
| 文件与学校登录 | 本机 Edge 和授权目录 | 本机同步代理或新的正式连接；不上传原登录态 |
| 模型密钥 | 当前 Windows 用户保护存储 | 独立密钥管理、用户授权和服务端访问策略 |
| 工作任务 | 本机 job 与 worker | 服务队列、配额、重试与可观测性 |
| Outlook | 桌面 public client | 重新设计云端授权和回调；遵守学校租户策略 |
| 通知 | 本机托盘和 Windows 通知 | 用户选择的云端通知渠道与送达机制 |

本地模型仍只能由其所在设备访问，云端不能默认调用学生 localhost。跨设备同步要设计冲突、撤销、删除与来源版本规则。当前只记录这些边界，不部署云端服务器或创建账号系统。

## 15 关键风险和后续验证设计

以下是实施前后需要收集的证据，不是已经执行的测试结果，也不重新划分开发周次。

| 验证项 | 应记录的证据 | 不满足时的处理 |
|---|---|---|
| Windows 单安装 | 干净电脑安装启动、依赖和模型准备、卸载数据保留 | 修复打包或清楚说明安装前置，不能宣称零依赖 |
| eDimension | 正常认证、课程选择、重复同步、改期和本地修改 | 手动导入继续可用；自动同步标记受限 |
| Outlook | SUTD 应用注册与 Mail.Read 委托同意、失效恢复 | 保留邮件/PDF 导入；自动接入仍为待验证 |
| 解析质量 | 代表性 PDF 公式、表格、PPTX、DOCX 与 Notebook 的提取对照 | 标记未支持区域并允许补充文本 |
| 检索范围 | 正确来源出现在候选中的比例、不同课程串入率、跨语言问题 | 调整分块、检索和模型；保留版本与数据集 |
| 学习解释 | 引用支持度、知识点覆盖、例题推导与教师/学生对照意见 | 修正流程或显示证据不足，不用流畅度代替正确性 |
| 日期提取 | 事项与日期字段正确率、缺失字段识别、冲突与人工修正保持 | 继续候选核对，不能静默加入或改期 |
| 任务与缓存 | 中断恢复、重试不重复副作用、材料更新时旧内容标记 | 修复状态事务与幂等；避免丢失已有进度 |
| 成本与性能 | 固定课程数据下的耗时、内存、向量数量和实际 API 用量 | 控制并发、缓存、范围或更换适配实现 |

评估数据使用可授权材料，建立参考答案、文档定位和日期标注。下载效率与人工操作对照；引导学习与普通文档问答对照；日期提取与原邮件或 brief 对照。样本数、指标分母、评价人和失败案例必须记录，数值阈值在团队和导师确认后填写。

## 16 团队任务和技术汇报

### 16.1 任务列表

1. 建立桌面与本机后端骨架，打通一个有类型的 IPC 和 HTTP 请求。
2. 定义统一数据实体、迁移、任务与错误契约。
3. 复用下载器，输出结构化清单、进度和登录恢复。
4. 完成代表性资料解析、来源位置、分块和本地检索。
5. 完成模型配置、调用限制、用量与凭据保护。
6. 完成知识点概览、逐点内容缓存、来源和学习记录。
7. 在共同能力上增加四种模式的流程处理器。
8. 完成学校信息来源、候选提取、人工核对和日历。
9. 完成托盘、提醒、日历导出与异常恢复。
10. 完成打包、许可清单、脱敏诊断和评估记录。

建议熟悉嵌入式的队友优先参与进程生命周期、同步与打包；另一位队友可从页面与资料列表开始；项目发起人重点贯通架构、RAG、学习流程与汇报。任务由团队根据兴趣和进度共同领取，接口和关键验证至少由两人理解，不固定负责人。

### 16.2 应能讲清的技术概念

| 概念 | 汇报时的解释 |
|---|---|
| 前后端分离 | 界面负责交互，后端负责课程与学习规则，通过明确数据约定协作 |
| IPC 和 HTTP | IPC 连接桌面 UI 与主进程，HTTP 连接主进程与 Python 本机服务 |
| RAG | 先查自己的课程资料，再把相关片段交模型解释，并保留来源 |
| embedding | 把文本转为可比较向量，用于查找；与生成答案的聊天模型分开 |
| 数据库与向量 | 数据库保存身份、版本和记录；向量帮助查找相近内容 |
| OAuth | 学生在学校或微软页面授权；应用取得有限令牌，不收集密码 |
| 幂等与版本 | 重试同一意图不重复新增；过期修改不能覆盖较新记录 |
| 缓存与恢复 | 已生成内容可继续使用，材料变化有版本提示，中断不丢弃已保存阶段 |
| 产品贡献 | 课程同步和来源、逐点引导、学习记录、学校安排核对，以及实际评估证据 |

## 17 决策记录和资料索引

### 17.1 本次决策记录

| 编号 | 决策 | 状态与后续 |
|---|---|---|
| TD-01 | 本机单安装目标及未来云端边界 | 用户确认；Windows 分发待验证 |
| TD-02 | Electron React TypeScript 与 Python FastAPI | 用户确认技术基线；版本与依赖锁定待实施 |
| TD-03 | SQLite 业务数据与轻量 RAG | 用户确认方向；具体模型和检索参数按评估调整 |
| TD-04 | 按需生成与版本缓存 | 用户确认；接口与缓存键按本文建议 |
| TD-05 | 内置日历、ICS、托盘后台 | 用户确认；系统通知和导出体验待验证 |
| TD-06 | Outlook 只读、受限导入备选和选定文本外发 | 用户确认；SUTD 授权待验证 |

当前技术共识补充 PRD v0.2 中与本次决策对应的 P 项，其余产品 P 细则继续保留。后续变更记录原因、替代方案、影响和证据，不抹去历史选择。每项来源链接支持相关平台事实；架构组合和字段是本项目的工程建议。

### 17.2 延伸阅读

- [Electron 安全建议](https://www.electronjs.org/docs/latest/tutorial/security/)
- [React 应用创建与构建工具选择](https://react.dev/learn/creating-a-react-app)
- [FastAPI 请求与响应设计](https://fastapi.tiangolo.com/features/)
- [Microsoft Graph 委托权限](https://learn.microsoft.com/en-us/graph/permissions-reference)
- [Microsoft MSAL Electron 登录](https://learn.microsoft.com/en-us/entra/identity-platform/tutorial-v2-nodejs-desktop)
- [AnythingLLM 自托管运行结构](https://github.com/Mintplex-Labs/anything-llm/blob/master/BARE_METAL.md)

技术资料核对日期为 2026年10月16日。版本、提供商能力和学校策略可能变化，具体实现应保存锁定版本和验证记录。

### 17.3 需求与技术设计对应

| 需求编号组 | 对应设计 |
|---|---|
| APP-01 至 APP-03 | 第 4、6、13 节的初次使用、首页、范围与生命周期 |
| MAT-01 至 MAT-09 及 SYNC-01 至 SYNC-11 | 第 7、8、10、11 节的下载、分类、资料版本与恢复 |
| CONTENT-01 至 CONTENT-10 | 第 6、8 节的知识点、来源、解释、例题和版本缓存 |
| POST-01 至 POST-08 | 第 6、7、8 节的逐点课后流程与短练习 |
| PRE-01 至 PRE-05 及 HW-01 至 HW-07 | 第 8.5 节的预习与作业处理器 |
| EXAM-01 至 EXAM-06 及 RECORD-01 至 RECORD-06 | 第 8、10 节的复习、学习记录、导出与恢复 |
| SET-01 至 SET-05 及 NFR-01 至 NFR-08 | 第 3、10 至 15 节的设置、安全、安装与验证 |
| INFO-01 至 INFO-12 及 CAL-01 至 CAL-12 | 第 7、9、10、11 节的信息、候选、日历与变更 |

覆盖全部 102 个需求编号；分组映射不表示各项已经实现，也不将未确认产品细则自动冻结。

### 17.4 分发许可与组件清单

| 组件或模型 | 当前官方许可信息 | 分发处理 |
|---|---|---|
| pypdf | BSD 3 Clause | 保留版权与许可文本 |
| python-docx 与 python-pptx | MIT | 保留版权与许可文本 |
| FastEmbed 与所选多语言 MiniLM 候选 | Apache 2.0 | 记录模型来源、版本、许可和适用通知 |
| react-markdown 与 FullCalendar 标准组件 | MIT | 保留声明；不默认加入收费 Premium 插件 |
| AnythingLLM GitHub 源码 | MIT | 与官方 Desktop 成品条款分别评估 |

上述是关键组件的初始清单。发布时还需按锁文件收集 Electron/Chromium、Python、ONNX、字体与所有间接依赖的声明；不能只把这张表当作完整分发审查。[pypdf 许可](https://github.com/py-pdf/pypdf/blob/main/LICENSE)、[DOCX 许可](https://github.com/python-openxml/python-docx/blob/master/LICENSE)、[PPTX 许可](https://github.com/scanny/python-pptx/blob/master/LICENSE)、[FullCalendar 许可](https://fullcalendar.io/license)
