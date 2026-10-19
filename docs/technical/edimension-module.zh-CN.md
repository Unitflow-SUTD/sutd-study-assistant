# eDimension 独立下载分类模块

更新日期：2026-10-19。对应 `SYNC-01` 至 `SYNC-10` 和 `MAT-03` 的首个实现部分；需求与架构基线仍见[产品需求](../requirements/PRD.zh-CN.md)和[技术设计](Technical_Design.zh-CN.md)。

当前把“学校连接 → 保存选课与下载设置 → 扫描附件 → 增量下载分类 → 结果核对”封装为可独立使用的 Python 模块，再让 FastAPI 与 Electron 调用相同入口。0.3.0 日常只用根目录 `启动.cmd`，见[使用说明](../../使用说明.md)和[接入快速开始](../../course-sync-quickstart.zh-CN.md)；实际学校验证与离线验证分别记录，不能互相替代。

## 每个组件为什么需要

| 组件 | 职责 | 给初学团队的解释 |
|---|---|---|
| `Settings` | 默认目录、学校地址、超时与公开分类规则 | 把运行选项集中在一处；不会读取原工具的真实配置 |
| `SessionManager` | 独立 profile、静默会话检查、正常交互登录与互斥 | 每次下载都先知道是登录问题还是网络问题，避免反复开登录页 |
| 学校 API 适配器 | 列课程、遍历内容、发现附件 | 把学校页面和接口细节隔离起来，未来学校变化时集中修改 |
| 分类规则 | 根据目录、标题、描述、文件名判断周次与类型 | 规则能解释；依据不足时保留原位置或待整理 |
| 下载器 | 临时下载、完整性检查、重复核对、本地修改保护 | 下载完成并确认后才成为正式资料，失败不会留下冒充完成的文件 |
| Manifest | 保存来源身份、哈希、结果与文件基线 | 再次同步有依据区分未变化、远程更新与本地编辑 |
| `SyncClient` | 协调上述步骤，提供进度与结构化结果 | 命令行和未来桌面界面都调用它，避免各写一套同步逻辑 |
| `SyncJob` / `ScanRunner` | 保存明确课程范围、每轮新客户端、单次或显式周期扫描、脱敏摘要 | 记住选择后直接运行；需要认证或本轮未完整成功时停止 |
| CLI 与启动器 | 中文选择向导、命令参数、准备运行环境 | 三人团队可以先直接使用这一部分，不必先完成整个桌面应用 |

资料目录与认证状态目录不能相同或互相包含。0.3.0 默认下载目录是 `工具根目录/课程资料`，状态目录是 `工具根目录/.unitflow/edimension`。启动器将根目录绝对路径写入本进程 `UNITFLOW_HOME`；独立库调用方可明确传 `Settings(application_dir=...)`，不以工作目录决定资料位置。构造 `Settings` 不创建目录，真正使用模块时才准备必要目录。

## 使用入口

双击根目录 `启动.cmd`。缺少本地运行环境或版本不匹配时，`tools/start-course-sync.ps1` 自动调用准备脚本；联网准备固定依赖，不打开学校页面。随后进入选课或主菜单。主菜单为 1 立即同步、2 课程选择、3 查看记录、4 前台定期扫描、5 下载设置、0 退出。下载设置可修改目录、同时下载数和类型层，不重新选课或访问学校。

带参数入口支持 `login/courses/preview/sync/configure/run/watch/history/migrate`；`preview`、`sync` 必须指定明确课程范围，`configure` 可保存明确课程。`--concurrency 1..5` 设置同时下载数，默认 4；`--type-directories` / `--no-type-directories` 控制类型层，默认不增加。无参数向导不会默认选全部课程。完整例子见[运行说明](../../services/backend/README.md)。

启动器只是便捷的命令行封装，不是 exe、Windows 桌面应用或安装包。当前锁文件要求 Windows x64 CPython 3.12，另外需要已安装的 Microsoft Edge。准备脚本在项目内建立 `.venv`，从官方 PyPI 安装 `requirements.lock` 中的二进制依赖并验证 SHA-256；锁文件缺失或解释器架构不匹配时停止。缓存与临时文件放在仓库 `.local` 下；不把开发机专属解释器路径写进项目，也不自动安装或替换浏览器。

## Python 的共同入口

```python
from pathlib import Path

from unitflow.adapters.edimension import Settings, SyncClient, SyncError

settings = Settings(output_dir=Path("D:/My Courses"))

try:
    with SyncClient(settings, on_progress=lambda event: print(event.phase)) as client:
        courses = client.list_courses()
        # 由使用者选择完整课程 ID；这里不自动选择全部课程。
        selected_course_ids = ("COURSE_ID",)
        plan = client.plan(selected_course_ids)
        # 展示计划后，按使用者本次意图决定是否调用 sync。
        report = client.sync(selected_course_ids)
        print(report.summary)
except SyncError as error:
    print(error.status.code, error.status.message)
```

示例 ID 是占位值，需替换为该学生可访问并选定的课程。`list_courses()` 返回 `Course` 元组；`plan()` 返回 `DownloadItem` 元组；`sync()` 返回包含每项结果的 `SyncReport`。发现未完成的位置通过 `client.discovery_errors` 及报告返回，计划条目数不能当成成功下载数。`SyncReport.connection_status` 保留连接异常的结构化状态，调用方可以区分需要登录、网络故障和其他失败。

## 0.3.0 保存范围与自动扫描合同

本轮用户授权先完善下载模块并封装。落实 `SYNC-01/02/04` 等现有下载要求：一次发起后完成选定课程扫描与增量下载；`SYNC-03` 的周期行为保留为显式选择，不改变整套桌面产品仍待确认的后台策略。

```python
from pathlib import Path
from unitflow.adapters.edimension import ScanRunner, Settings, SyncJob

settings = Settings(application_dir=Path("D:/Unitflow"), interactive=False)
job = SyncJob.load(settings.data_dir / "sync-job.json")
result = ScanRunner(settings, job).run_once()
print(result.report.status, result.report.summary)
```

- `SyncJob` 保存明确课程编号、资料目录、间隔、并发和类型层选项。schema 2 兼容读取 schema 1；配置严格校验并原子替换，不接受空范围、重复 JSON 字段或未知字段，加载配置时拒绝相对输出路径，配置坏了不回退为扫描全部。底层默认 `Settings(download_concurrency=4, include_type_directory=False)`；并发范围为 1–5。
- `ScanRunner.run_once(interactive=False)` 是一次完整扫描入口；CLI 普通同步可显式允许本人正常认证。返回 `ScanResult(report, record)`，其中 `report` 保留每个文件的结果，`record` 只含脱敏摘要。
- `ScanRunner.watch(stop_event)` 每轮创建并关闭新客户端，避免复用缓存附件计划而漏掉新资料。仅完整成功时等待下一轮；部分失败、冲突、认证异常、取消和日志失败都停止。等待可取消，电脑唤醒后不补跑多轮。
- 每轮请求前写 `RUN_STARTED`，完成写 `RUN_FINISHED` 到私有 `scan-runs.jsonl`；结束记录失败保留实际完成项，停止后续扫描，不重复发请求来“修复日志”。独立运行器锁与会话锁互不嵌套占用同一文件。
- 日志白名单只有运行编号、UTC 时间、状态、实际计数、课程数量和固定错误码，不保存课程名/编号、文件名、网址、认证内容或任意异常正文。CLI 历史显示固定中文标签与计数，并容忍损坏行。

日常由 `启动.cmd` 的菜单进入同一套接口；周期扫描须本人选择菜单 4 或显式执行 `启动.cmd watch`，窗口退出即停止，不会安装后台服务、系统任务、自动跟进或开机启动。旧四个 cmd 仅在 `tools/legacy` 保留兼容。程序扫描与分类本身不调用大模型。

没有当前配置时，菜单只检测旧 Unitflow `sync-job.json`/`manifest.json` 是否存在，并提供导入、新配置或退出；不会自动搬运。`migrate` 及 `--from-data-dir` 仅在本人明确执行后处理旧 Unitflow 记录，默认来源为旧 `%LOCALAPPDATA%/Unitflow/edimension`。课程材料只复制旧清单登记的文件；相应记录及本人旧 Unitflow 专属 profile/快照一并导入，认证文件只作不解析内容的复制。保留原来源，目标资料和私有目录必须为空；构造新 `Settings` 或改变默认目录不会自行迁移旧盘符资料。不读取日常 Edge 登录库，也不迁入参考原型的运行数据。

调用方在同一个 worker 线程内使用整个 `with` 块；Playwright 对象不跨线程共享。其他线程只能调用 `client.cancel()` 请求取消，以便未来界面的“停止”按钮使用。CLI 捕获 `Ctrl+C` 后也调用取消并关闭自己拥有的上下文。

## 学校连接状态与恢复

| 状态 | 含义 | 使用者下一步 |
|---|---|---|
| `VALID` | 已通过学校接口确认会话可用 | 静默继续本次已选课程任务 |
| `NEEDS_LOGIN` | 学校明确要求认证 | 由学生在学校正常页面登录，完成 MFA 后继续 |
| `NETWORK_ERROR` | 超时、网络或学校服务暂时异常 | 稍后重试，不把它当作密码或登录过期 |
| `PERMISSION_DENIED` | 学校拒绝访问 | 检查所选课程权限，不无限循环登录 |
| `UNKNOWN` | 响应不符合预期、依赖或本地运行条件异常 | 根据脱敏错误码处理；避免猜成认证失效 |

这些是来源连接状态，不是技术设计中的长任务状态。以后接入任务系统时，只有确需等待学生认证才进入 `WAITING_AUTH`，网络问题不能统一映射为等待登录。

默认用 Unitflow 专属 persistent profile 复用登录，并管理自己的认证快照，不读取或 mirror 学生日常 Edge 的 Cookie 库，也不迁入原型的 state/profile。会话有效时静默复用；学校要求验证时才进入交互流程。批次内集中处理重新认证并更新请求上下文，保留已经完成的项目；不承诺绕过学校期限、自动完成 MFA 或永不重登。`--non-interactive` 仅允许复用现有会话，需要交互时退出并提示。

原工具频繁登录的真实根因与学校具体策略仍未知。13:34 手动检查中，模块自己的快照恢复仍返回 401，距上次成功约 9 小时 7 分钟；这不能解释为精确的学校有效期，也未测试 EASE 是否可通过正常 SSO 重新恢复。详见[会话记录](verification/2026-10-18-session-duration-protocol.md)。

## 下载、分类与本地文件

当前默认布局为“课程 / 周次或原位置 / 文件”，保留较简单的原版风格；可以启用“类型”子目录，不开放任意布局模板。类型包括 Notes、Slides、Assignments、Exams、Readings、Videos，无法判断时进入 Others；周次无法可靠识别时保留可用原位置，完全没有依据则进入 `_Unsorted`。分类只使用明确规则，不运行大模型；个人手动分类编辑界面尚未建立。自动分类会重新计算；同步时把清单登记的旧文件复制到新分类位置并保留原件，继续使用旧 SHA 基线识别本地编辑，遇到冲突停止。只有同一资料根内 `classification_source=manual` 的明确手动分类路径保留。

来源身份与文件名分开。同名但不同来源的附件保留各自身份；同一附件重复同步先核对基线。下载先写临时文件，通过检查后再登记，登录页面等异常内容不会当作课程文件保存。

0.2.0 拒绝未请求却返回的 206/`Content-Range`，避免分片被登记为完整附件；同一远程冲突通过受限路径与重新核对哈希后复用已登记副本；文件名总长度包括扩展名，并防止截断产生 Windows 保留名称。

本地文件有修改时不静默覆盖：保留本地版本，并把远程版本另存为冲突副本；远程更新正常替换时也保留旧版本。冲突仍需学生决定如何整理，不宣称已经实现人工分类或冲突解决界面。用户移动文件不会被自动猜测为已重新关联。

取消、断网或进程退出后，已完成并登记的文件保留。再次同步会核对已完成文件，并重新处理未完成文件；这是按文件恢复，不是 HTTP 字节断点续传。单独文件失败不会把发现的全部链接计为成功，页面或命令行应分别说明新增、更新、未变化、冲突、失败和未完成发现。

当前 Manifest 是该独立模块自己的同步清单，不代替整体架构中未来的 SQLite job、job_event、checkpoint 与 SSE 契约。窗口托盘、任务数据库和显式退出的完整应用生命周期留到主应用接入时实现。

## 团队封装与验收

`pyproject.toml` 定义 `unitflow-backend==0.3.0` 与 `unitflow-course-sync` 命令入口。准备脚本在核对运行依赖后安装本地包或随 ZIP 的 wheel，因此无需依赖工作目录导入源码。构建工具单独固定为 setuptools 80.9.0，构建工具锁与运行依赖锁分开。

`tools/package-course-sync.py` 在已安装固定构建工具时离线生成 wheel、Windows 启动 ZIP 与 SHA-256 清单。ZIP 根只有 `启动.cmd` 和 `使用说明.md`，其余辅助文件在子目录。只暂存白名单源码、工具、锁文件和说明；不带 `.local`、`.unitflow`、`课程资料`、虚拟环境、浏览器状态或运行清单，即使运行目录含 `.py` 也不入包。wheel 是主程序集成入口，ZIP 是队友直接试用入口，均不是免 Python 的桌面安装器。构建与安装方式依据 [PyPA packaging projects](https://packaging.python.org/en/latest/tutorials/packaging-projects/) 和 [pip 本地项目安装](https://pip.pypa.io/en/stable/topics/local-project-installs/)。

此前 0.2.0 的 85 项离线测试覆盖合成学校全链路及中文/空格路径的包安装，见[历史验收记录](verification/2026-10-18-edimension-v0.2.md)。0.3.0 的新增设置、并发、导入与入口按离线证据单独验收；没有重新登录或全量请求真实学校，先前真实 3 文件样本不扩大为本轮全量实测。

## 资料保护、来源与验证记录

模块固定访问 eDimension 学校来源；密码与 MFA 在学校页面完成，不要求学生提供密码、Cookie 或令牌。认证信息不进入 CLI 错误输出。课程文件、Manifest 与认证状态均属个人运行数据，不能提交 Git；诊断时只提供脱敏错误码和摘要。

实现参考本机 `D:/SUTD/edimension-sync` 的公开源码，迁入的是下载、分类与清单等代码逻辑，没有迁入真实配置、认证快照、Cookie、运行数据库、课程材料或虚拟环境。本次未见原型明确许可证，不擅自声明其许可状态；对外分发前需确认来源授权与学校使用边界。

2026-10-18 经用户授权完成真实登录、课程列表、单课附件发现、3 份文件抽样下载及重复核查，多次新进程静默复用了登录态；12 项离线回归测试通过。实测修复了正常无附件响应阻断扫描及下划线分隔周次漏识别，证据见[验证记录](verification/2026-10-18-edimension-live.md)。其他课程、长期登录期限、真实中断恢复及更广分类质量尚待验证。当前没有交付 RAG、Outlook、FastAPI 服务或 Electron 界面；资料下载成功不等于资料已解析或可学习。

参考官方资料：[Playwright 浏览器与 Edge channel](https://playwright.dev/python/docs/browsers#google-chrome--microsoft-edge)、[认证状态与保护要求](https://playwright.dev/python/docs/auth)。官方资料说明组件能力，不能替代本项目在 SUTD 环境的验证。
