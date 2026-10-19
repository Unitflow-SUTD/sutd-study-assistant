# Unitflow 课程扫描下载模块

0.3.2 提供可独立运行并供主程序调用的 eDimension 模块：保存选课、扫描附件、增量下载、本地修改保护、单次或显式前台定期扫描、脱敏结果记录。团队便携包内置运行环境，解压后通过 `Unitflow.exe` 使用英文控制台菜单（学校课程名和原始文件名保持原语言）；业务逻辑仍保留为 Python 模块，供后续主程序共用后端环境。完整 Electron 界面和自动升级尚未实现。日常入口见根目录[英文使用说明](../../USER_GUIDE.md)和[中文说明](../../使用说明.md)。

## 便携版与本地目录

团队用户下载 `Unitflow-course-sync-0.3.2-windows-portable.zip`，完整解压 `Unitflow-course-sync-0.3.2` 文件夹，双击 **Unitflow.exe**。包内带 Python 3.12、Playwright 的 Node 驱动及固定依赖；无需安装 Python、Node 或首次运行 pip。系统仍需 Windows x64、已安装的 Microsoft Edge、能访问学校的网络及本人认证。保留同目录完整的 `_internal`，只取出 EXE 不可运行。

便携入口使用 EXE 所在根目录，源码启动器通过绝对 `UNITFLOW_HOME` 指定根目录，均不依赖当前工作目录。默认路径：

| 内容 | 位置 |
|---|---|
| 下载资料 | `工具目录/Course Materials/`（新安装；仅在英文目录不存在时沿用已有同级 `课程资料`，两者均存在时优先英文目录） |
| 私有设置、profile、快照、Manifest、扫描摘要 | `工具目录/.unitflow/edimension/` |
| 便携运行材料 | `工具目录/_internal/` |
| 源码开发环境（不在便携包内） | `仓库/services/backend/.venv/` |
| 源码准备缓存（不在便携包内） | `仓库/.local/` |

已保存任务继续使用准确原输出路径，包括中文或自定义位置；升级不会自动改名或搬动资料。

资料目录与私有状态目录必须完全分开，不能相同或互相包含。构造 `Settings` 不创建目录，也不读取认证状态；真正使用模块时才准备必要目录。独立库调用方应明确传 `Settings(application_dir=...)`，避免安装位置不可写。

更新时关闭工具和它打开的浏览器，保留同一根目录下 `.unitflow` 与资料，用新版配套 EXE 和完整 `_internal` 更新运行材料；不要混用不同版本文件或分发整个已用目录。用户数据不属于运行依赖，也不进入发布 ZIP。0.3.0 starter 需要外部 Python，仅保留为历史源码分发形式；其安装测试不证明便携版已验收。

## 源码开发环境

仓库保留 **启动.cmd** 作为源码入口。这条开发路径需要 Windows x64 CPython 3.12 和 Edge；缺环境或版本不匹配时调用 `tools/setup-course-sync.ps1`，联网准备固定依赖和本地模块。准备本身不访问学校。缺少可识别的 Python 时，可在仓库根目录的 PowerShell 中指定真实解释器：

```powershell
.\tools\legacy\setup-course-sync.cmd -PythonPath "C:\Path\To\Python312\python.exe"
```

旧 `setup/start/run/watch-course-sync.cmd` 均位于 `tools/legacy/`，仅作兼容辅助。准备脚本核对 `requirements.lock` 的固定二进制依赖及 SHA-256；源码模式另用 `requirements-build.lock`，随包模式核对并安装 wheel。锁缺失或 Python 版本、架构不匹配时停止，不自动放宽依赖。默认使用本机 Edge，不升级或复制日常浏览器。[Playwright 浏览器说明](https://playwright.dev/python/docs/browsers#google-chrome--microsoft-edge)

## 选课、下载设置和记录

英文主菜单：1 Sync now（立即同步），2 Change courses（更改课程），3 View history（查看记录），4 Periodic scan（前台定期扫描），5 Download settings（下载设置），0 Exit（退出）。不会默认扫描全部课程。选择保存在私有 `sync-job.json`；保存设置本身不启动定期扫描。

默认同时下载 **4** 份附件，可选 **1–5**。默认布局是“课程 / 周次或原区域 / 文件”；可选增加类型子目录。周次依学校目录、标题和文件名等明确规则判断，依据不足时保留原位置或 `_Unsorted`；启用类型层时未知类型进入 `Others`。分类不调用大模型。自动分类重新计算；同步时将清单登记的旧文件复制到新分类位置并保留原件和旧 SHA 基线，冲突停止。只有同一资料根内 `classification_source=manual` 的明确手动分类路径沿用原位置。

“下载设置”只修改目录、并发或类型层，不必重新选课，也不访问学校。版本化配置 schema 2 保存这些选项，兼容 schema 1；配置损坏、空范围或非法参数会停止，不回退为全部课程。

`scan-runs.jsonl` 在每轮请求前记录开始，完成后记录结果摘要，只含运行编号、时间、课程数量、计数和固定错误码；不含课程名/编号、文件名、网址、Cookie 或异常原文。未结束记录表示运行中或中断，需要本人核对；不会自动重发请求来补日志。

## 命令入口

普通用户使用菜单即可。以下命令供开发者从便携根目录执行；`COURSE_ID` 是占位值，需替换为本人明确选定的课程完整编号。源码环境可将 `Unitflow.exe` 换为 `启动.cmd`。

```powershell
.\Unitflow.exe --help
.\Unitflow.exe courses
.\Unitflow.exe preview --course-id "COURSE_ID"
.\Unitflow.exe configure --course-id "COURSE_ID" --concurrency 4 --no-type-directories
.\Unitflow.exe run
.\Unitflow.exe run --non-interactive
.\Unitflow.exe watch --interval-minutes 60
.\Unitflow.exe history
.\Unitflow.exe sync --course-id "COURSE_ID" --output "D:\My Courses" --concurrency 2 --type-directories
.\Unitflow.exe migrate
.\Unitflow.exe migrate --from-data-dir "D:\My Old Unitflow State"
```

`--concurrency` 接受 1–5；`--type-directories` / `--no-type-directories` 选择是否增加类型层。`--output`、`--data-dir` 支持明确路径覆盖。`configure` 保存设置；`run` 的临时参数不自动改写已保存选择。具体参数归属见对应子命令 `--help`。

`--non-interactive` 仅允许复用 Unitflow 自己的会话，需要学校认证时退出，不弹登录页。密码和 MFA 始终由学生在学校页面完成；不绕过学校要求。

## 导入旧 Unitflow 记录

只有菜单明确选择导入，或本人执行 `migrate` 后才处理旧记录。默认来源是旧 `%LOCALAPPDATA%/Unitflow/edimension`；`--from-data-dir` 可指定本人旧 Unitflow 状态目录。课程材料只复制旧清单登记的文件，连同相应记录和本人旧 Unitflow 的专属 profile/快照导入，保留原来源；新默认目录本身不会触发旧盘符迁移。新资料目录和新私有目录必须为空，不覆盖已有目标。按导入摘要核对复制及缺失数量，重新启动检查设置后再同步。

此入口用于 Unitflow 自己的记录，不读取日常 Edge 登录库，也不迁入参考原型 `D:/SUTD/edimension-sync` 的认证、配置或资料。私有状态与课程资料不能提交 Git 或随软件分享。

## 定期扫描、认证和文件保护

`watch` 只在本人启动后以前台窗口运行。每轮重新扫描，关闭自己拥有的客户端后等待；完整成功才继续。登录失效、冲突、部分失败、取消或日志失败都会停止，不反复认证。关闭窗口或 `Ctrl+C` 停止；休眠时不运行，恢复后不补跑多轮。不设置系统计划任务、后台服务、开机启动或 Codex 自动跟进。

会话可用时复用，网络错误与认证失效分别报告。登录有效期由学校决定，不能保证永久有效；本轮浏览器登录方式没有改变。用户已接受固定的 Unitflow 专属独立 Edge 用户，并希望通过 Edge 原生密码管理实现首次保存、重开后填充；此体验尚待真实验证，Unitflow 不另存密码配置。会话有效期实验的 heartbeat 仍暂停。[认证状态保护要求](https://playwright.dev/python/docs/auth)

重复同步按来源身份和文件基线核对。同名不同来源附件保留独立身份；本地修改不被静默覆盖，冲突保留本地和远程副本。已完成文件保留，重新运行按文件核对，不支持 HTTP 字节断点续传。不要同时运行多个使用相同会话或输出目录的实例。

## 主程序调用与构建

公共入口包括 `Settings`、`SyncClient`、`SyncJob`、`ScanRunner`、`ScanResult` 和共享值对象；示例见 [examples/course_sync.py](examples/course_sync.py)，职责与状态见[仓库中的模块说明](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.2/docs/technical/edimension-module.zh-CN.md)。在单个 worker 内使用同步 API，不跨线程共享 Playwright 对象。便携打包不改变这些模块接口；未来主程序共用一份后端运行环境，而不是每项功能各携带一份 Python。

```powershell
# 从根目录执行；仅使用已准备好的固定构建工具，构建本身不联网
.\services\backend\.venv\Scripts\python.exe -X utf8 tools/package-course-sync.py

# 另建 Windows x64 CPython 3.12 构建环境，按 requirements.lock 与
# requirements-portable.lock 准备固定依赖后，使用该环境的 python 执行
# （以下路径仅示例；不使用自己的已用目录作为发布输入）
.\.local\portable-build\Scripts\python.exe -X utf8 tools/package-course-sync-portable.py --output dist/course-sync-v0.3.2

# 从 services/backend 执行离线回归，不访问学校
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

源码构建生成 `unitflow_backend-0.3.2-py3-none-any.whl`、仅供开发使用的 starter ZIP 和 `SHA256SUMS`；0.3.2 团队发布只分发便携包。便携构建另生成 `Unitflow-course-sync-0.3.2-windows-portable.zip`，含一个 EXE、配套 `_internal` 和说明材料。便携包不携带 wheel、源码开发虚拟环境或安装脚本。构建以明确输入收集运行依赖和随包文档，排除 `.unitflow`、`Course Materials`、`课程资料`、`.local`、认证状态和课程运行数据，即使运行目录里有 `.py` 也不纳入。便携设计和官方依据见[ADR 0004](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.2/docs/decisions/0004-portable-course-sync-runtime.md)；实际体积和检查范围见[本版验收记录](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/course-sync-v0.3.2)。

高级本地诊断可单独运行 `Unitflow.exe --diagnose`（运行信息和 Edge 位置检查）、`--diagnose-driver`（额外启动驱动）或 `--diagnose-browser`（额外使用临时空白 profile 打开本机 Edge 的 `about:blank`）。这些诊断不访问学校，不读取日常 Edge 资料，也不使用真实 Unitflow 登录状态；默认启动不会自动执行浏览器诊断。诊断信息含本机应用路径，反馈前仍需本人脱敏。

此前真实学校证据覆盖一门课程的 34 个附件发现、3 份样本下载和重复核对；见[真实验证记录](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.2/docs/technical/verification/2026-10-18-edimension-live.md)。之后手动检查确认保存会话需要重新登录，不能据此认定精确失效期限。本轮便携封装以离线验证为准，没有新增学校全量下载或密码填充通过的声明。

本模块不启动 FastAPI、Electron、RAG 或 Outlook；下载成功不表示资料已解析或可用于问答。实现参考本机 `D:/SUTD/edimension-sync` 的公开源码部分，本次未见明确许可证，不能据此声明对外分发授权；公开发布前需确认来源权利与学校规则。
