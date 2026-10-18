# Unitflow 课程下载与分类模块

这一部分提供可单独运行和供主程序调用的 eDimension 扫描下载模块。0.2.0 支持保存选课、按已选范围一键同步、显式前台定期扫描、每轮脱敏记录，并产出 wheel 与精简启动 ZIP。当前入口是中文命令行，还不是免 Python 的 exe 或桌面安装包。直接使用见[快速开始](../../course-sync-quickstart.zh-CN.md)。

## 第一次使用

当前依赖锁适用于 Windows x64 CPython 3.12；同时需要本机 Microsoft Edge。在仓库根目录双击 `setup-course-sync.cmd`，准备 `services/backend/.venv` 与固定版本依赖。准备脚本不会打开学校页面，也不会下载课程资料。

随后双击仓库根目录的 `start-course-sync.cmd`。向导会：

1. 请你确认或输入资料保存目录；默认是 `Documents/Unitflow/Courses`。
2. 检查学校会话。需要认证时打开 Unitflow 专属 Edge 窗口，由你完成学校正常登录与 MFA。
3. 列出课程，请你输入序号，多门课可用空格或逗号分隔，保存明确选择。
4. 输入 `d` 开始扫描、下载分类；直接回车只保存设置。附件计划可另用 `preview` 查看。
5. 显示新增、更新、未变化、冲突和失败等实际结果。

不会默认同步全部课程。选择保存在私有 `sync-job.json`，之后双击 `run-course-sync.cmd` 即按保存范围同步；`start-course-sync.cmd` 提供更改选择和查看记录的菜单。保存设置本身不会启动定期扫描。

如果准备脚本找不到 Python，可在仓库根目录的 PowerShell 中指定真实解释器：

```powershell
.\setup-course-sync.cmd -PythonPath "C:\Path\To\Python\python.exe"
```

准备脚本从官方 PyPI 安装同目录 `requirements.lock` 固定的二进制依赖并核对 SHA-256；锁定文件缺失时会停止。其他 Python 版本、解释器或架构需要另行生成对应锁文件，脚本不会自动放宽版本。缓存与安装临时文件放在仓库 `.local` 下。它不升级或覆盖日常 Edge。Chromium 是 Python API 中可显式选择的替代项，需自行准备其浏览器安装；默认入口使用已安装的 Edge。[Playwright 浏览器说明](https://playwright.dev/python/docs/browsers#google-chrome--microsoft-edge)

## 指定操作

以下命令从仓库根目录执行。`COURSE_ID` 需替换为 `courses` 显示的完整 ID；例子不是实际课程。

```powershell
.\start-course-sync.cmd login
.\start-course-sync.cmd courses
.\start-course-sync.cmd preview --course-id "COURSE_ID"
.\start-course-sync.cmd sync --course-id "COURSE_ID" --output "D:\My Courses"
.\start-course-sync.cmd sync --course-id "COURSE_A_ID" --course-id "COURSE_B_ID"
.\start-course-sync.cmd sync --course-id "COURSE_ID" --non-interactive
.\start-course-sync.cmd configure --course-id "COURSE_ID" --output "D:\My Courses"
.\run-course-sync.cmd
.\start-course-sync.cmd run --non-interactive
.\start-course-sync.cmd history
.\watch-course-sync.cmd --interval-minutes 60
.\start-course-sync.cmd --help
```

`--non-interactive` 只复用已保存的学校会话；如果确需登录，操作退出并提示，不弹登录页面。它不会替你绕过认证。`--data-dir` 可另行指定 Unitflow 的会话和同步状态目录；该目录必须与资料目录完全分开，不能相同或互相包含。

`configure --course-id` 可离线保存确切选择，下次同步仍会确认它属于当前账号；省略 ID 则进入正常选课向导。配置损坏或未选课程时不会默认为全部课程。`run --output` 只覆盖本次输出目录，重新保存需使用 `configure`。

`watch` 是显式前台程序，每轮新建客户端、重新扫描并关闭自己的浏览器，然后等待；只在完整成功后继续下一轮。登录失效、冲突、部分失败或日志保存失败都会停止，不自动重复认证，也不创建系统任务、开机启动或 Codex 自动跟进。窗口退出即停止。休眠唤醒不会补跑所有错过的轮次。扫描与分类不调用大模型。

`scan-runs.jsonl` 保存每轮起止、课程数量、结果计数和固定错误码，先记录开始再访问学校；不保存课程名、课程 ID、文件名、网址、Cookie 或异常原文。未结束的开始记录代表运行中或中断，需要本人核对，不自动重发请求。

不通过启动器时，可在 `services/backend` 目录使用本模块：

```powershell
.\.venv\Scripts\python.exe -m unitflow.adapters.edimension courses
```

## 文件和登录态

固定布局为“课程 / 周次或原位置 / 类型 / 文件”。周次依学校目录、标题和文件名等规则判断；无法确定时保留可用的原始位置或进入 `_Unsorted`，类型不明确进入 `Others`。这是可解释的分类规则，不调用大模型。

Unitflow 在 `%LOCALAPPDATA%/Unitflow/edimension` 保存自己的浏览器 profile 与同步状态，独立于日常 Edge，也独立于原型工具。模块不会 mirror 或复制日常浏览器登录库。该目录可能包含敏感认证信息，不应提交 Git、发送给他人或作为课程资料分享。[Playwright 认证状态说明](https://playwright.dev/python/docs/auth)

会话可用时静默继续；网络失败会提示重试，不直接认定登录过期。学校是否要求重新认证由学校决定，不能承诺永不重登。不要同时运行多个使用同一会话或资料目录的同步实例。

重复同步按来源身份与文件基线核对。同名附件会保留独立身份；本地编辑不被静默覆盖，遇到冲突会保留本地内容并标记远程副本。按 `Ctrl+C` 请求停止，已完成文件保留；再次同步以文件为单位核对和重试，不提供字节断点续传。

## 当前交付边界

源码入口与封装已经建立，当前开发机的独立虚拟环境与锁定依赖已准备成功。2026-10-18 此前真实完成学校登录、单课 34 个附件发现和 3 份样本下载；重新核查全部未变化，文件哈希一致，多次新进程复用了登录态。最初 12 项离线回归覆盖无附件条目和 `Week3_…` 分类；真实证据见[验证记录](../../docs/technical/verification/2026-10-18-edimension-live.md)。13:34 的手动检查确认保存的会话需要重新登录；不承诺跨夜有效。

在本目录运行离线回归（不会访问学校）：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

真实验证仅覆盖当前账号与一门课程的小样本；其他课程、全量下载、学校长期有效期及真实中断恢复仍需继续验证。

此模块暂不启动 FastAPI、Electron 或学习检索服务，不读取 Outlook。课程下载成功也不表示资料已经解析或可用于学习问答。

## 构建与主程序接入

准备脚本在核对运行依赖后会安装本地项目或随包 wheel，并检查任意目录导入和命令入口。构建工具单独由 `requirements-build.lock` 固定；不放宽现有 Windows x64 CPython 3.12 运行锁。

```powershell
# 从仓库根目录执行；构建时不联网，只使用已准备的固定构建工具
.\services\backend\.venv\Scripts\python.exe -X utf8 tools/package-course-sync.py
```

`dist/` 产出 wheel、精简启动 ZIP 和 `SHA256SUMS`。按明确源码与工具白名单构建，不把个人登录态、课程文件、清单、运行日志或虚拟环境打进包。主程序调用示例见 `examples/course_sync.py`；公开入口包括 `Settings`、`SyncClient`、`SyncJob`、`ScanRunner`、`ScanResult` 与相应返回类型。详见[模块说明](../../docs/technical/edimension-module.zh-CN.md)。

组件职责、Python 调用方式与状态解释见[模块说明](../../docs/technical/edimension-module.zh-CN.md)。原型来源为本机 `D:/SUTD/edimension-sync` 的公开源码部分；本次未见该原型的明确许可证，不能据此声明已取得对外分发授权，发布前需确认来源权利和学校规则。
