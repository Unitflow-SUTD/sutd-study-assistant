# eDimension 独立下载分类模块

记录日期：2026-10-18。对应 `SYNC-01` 至 `SYNC-10` 和 `MAT-03` 的首个实现部分；需求与架构基线仍见[产品需求](../requirements/PRD.zh-CN.md)和[技术设计](Technical_Design.zh-CN.md)。

当前先把“学校连接 → 选课程 → 附件计划 → 下载分类 → 结果核对”封装为可独立使用的 Python 模块，再让 FastAPI 与 Electron 调用相同入口。本文件记录代码职责与使用方式，不表示学校端流程已经验证。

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
| CLI 与启动器 | 中文选择向导、命令参数、准备运行环境 | 三人团队可以先直接使用这一部分，不必先完成整个桌面应用 |

资料目录与认证状态目录不能相同或互相包含。默认下载目录是 `Documents/Unitflow/Courses`，状态目录是 `%LOCALAPPDATA%/Unitflow/edimension`；非 Windows 的状态默认路径为 `~/.local/share/Unitflow/edimension`。构造 `Settings` 不创建目录，真正使用模块时才准备必要目录。

## 使用入口

第一次从仓库根目录运行 `setup-course-sync.cmd` 准备本地虚拟环境。准备过程需要网络安装锁定依赖，但不会打开学校。之后运行 `start-course-sync.cmd`，确认目录、按序号多选课程、查看计划，输入 `d` 才执行下载。只看计划时直接回车即可。

带参数的入口支持 `login`、`courses`、`preview` 和 `sync`；仅 `preview`、`sync` 接受可重复的 `--course-id`，且必须明确指定至少一门课程。无参数向导也不会默认选择全部课程。完整例子见[运行说明](../../services/backend/README.md)。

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

示例 ID 是占位值，需替换为该学生可访问并选定的课程。`list_courses()` 返回 `Course` 元组；`plan()` 返回 `DownloadItem` 元组；`sync()` 返回包含每项结果的 `SyncReport`。发现未完成的位置通过 `client.discovery_errors` 及报告返回，计划条目数不能当成成功下载数。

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

原工具频繁登录的真实根因与学校有效期尚未实测。超时和 5xx 不再被统一当成“登录失效”，但该改进仍需真实场景验证。

## 下载、分类与本地文件

当前布局固定为“课程 / 周次或原位置 / 类型 / 文件”，不开放任意布局模板。默认类型包括 Notes、Slides、Assignments、Exams、Readings、Videos，无法判断时进入 Others；周次无法可靠识别时保留可用原位置，完全没有依据则进入 `_Unsorted`。分类只使用明确规则，不运行大模型；个人手动分类编辑界面尚未建立。

来源身份与文件名分开。同名但不同来源的附件保留各自身份；同一附件重复同步先核对基线。下载先写临时文件，通过检查后再登记，登录页面等异常内容不会当作课程文件保存。

本地文件有修改时不静默覆盖：保留本地版本，并把远程版本另存为冲突副本；远程更新正常替换时也保留旧版本。冲突仍需学生决定如何整理，不宣称已经实现人工分类或冲突解决界面。用户移动文件不会被自动猜测为已重新关联。

取消、断网或进程退出后，已完成并登记的文件保留。再次同步会核对已完成文件，并重新处理未完成文件；这是按文件恢复，不是 HTTP 字节断点续传。单独文件失败不会把发现的全部链接计为成功，页面或命令行应分别说明新增、更新、未变化、冲突、失败和未完成发现。

当前 Manifest 是该独立模块自己的同步清单，不代替整体架构中未来的 SQLite job、job_event、checkpoint 与 SSE 契约。窗口托盘、任务数据库和显式退出的完整应用生命周期留到主应用接入时实现。

## 资料保护、来源与验证记录

模块固定访问 eDimension 学校来源；密码与 MFA 在学校页面完成，不要求学生提供密码、Cookie 或令牌。认证信息不进入 CLI 错误输出。课程文件、Manifest 与认证状态均属个人运行数据，不能提交 Git；诊断时只提供脱敏错误码和摘要。

实现参考本机 `D:/SUTD/edimension-sync` 的公开源码，迁入的是下载、分类与清单等代码逻辑，没有迁入真实配置、认证快照、Cookie、运行数据库、课程材料或虚拟环境。本次未见原型明确许可证，不擅自声明其许可状态；对外分发前需确认来源授权与学校使用边界。

2026-10-18 经用户授权完成真实登录、课程列表、单课附件发现、3 份文件抽样下载及重复核查，多次新进程静默复用了登录态；12 项离线回归测试通过。实测修复了正常无附件响应阻断扫描及下划线分隔周次漏识别，证据见[验证记录](verification/2026-10-18-edimension-live.md)。其他课程、长期登录期限、真实中断恢复及更广分类质量尚待验证。当前没有交付 RAG、Outlook、FastAPI 服务或 Electron 界面；资料下载成功不等于资料已解析或可学习。

参考官方资料：[Playwright 浏览器与 Edge channel](https://playwright.dev/python/docs/browsers#google-chrome--microsoft-edge)、[认证状态与保护要求](https://playwright.dev/python/docs/auth)。官方资料说明组件能力，不能替代本项目在 SUTD 环境的验证。
