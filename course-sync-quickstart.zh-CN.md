# Unitflow 课程扫描下载工具 · 0.2.0 团队试用版

把选定课程的附件扫描、下载并按课程、周次或原位置、资料类型整理。重复运行会核对更新，保留本地修改；扫描和分类不调用大模型。

## 第一次使用

1. 完整解压启动包；电脑需已安装 **Windows x64 CPython 3.12** 和 **Microsoft Edge**。
2. 双击 `setup-course-sync.cmd`，联网准备固定依赖并安装随包模块。此步骤不会登录学校或下载课程。
3. 双击 `start-course-sync.cmd`，选择资料保存目录和要扫描的课程。需要登录时，在打开的学校页面自行完成密码与手机认证。
4. 保存选择后，输入 `d` 开始首次扫描下载；直接回车则只保存设置。

若准备程序找不到 Python，在当前文件夹的 PowerShell 中执行：

```powershell
.\setup-course-sync.cmd -PythonPath "C:\Path\To\Python312\python.exe"
```

## 日常使用

| 入口 | 用途 |
|---|---|
| `run-course-sync.cmd` | 按保存的课程选择扫描下载一次，结束后可关闭窗口 |
| `start-course-sync.cmd` | 立即同步、更改课程和目录、查看记录、选择定期扫描 |
| `watch-course-sync.cmd` | 显式启动当前窗口的定期扫描，默认每轮结束后等待 60 分钟 |

定期扫描需要电脑与当前程序运行，屏幕可以关闭；关闭窗口或按 `Ctrl+C` 停止。电脑休眠期间不会扫描，恢复后按当前情况检查一次，不补跑错过的所有轮次。出现登录失效、下载失败或冲突时会停止；先用一次普通同步完成认证或处理问题，再手动启动定期扫描。工具不设置开机启动或系统计划任务。

## 文件、认证和记录

- 默认资料目录：`Documents/Unitflow/Courses`，可自行选择。
- 私有设置、登录状态、清单和扫描摘要：`%LOCALAPPDATA%/Unitflow/edimension`。不要把整个目录分享给队友。
- 本地记录：启动菜单选择“查看记录”，或运行 `start-course-sync.cmd history`。
- 下载布局：课程 / 周次或原位置 / 类型 / 文件。无法识别的类型进入 `Others`。
- 本地已修改文件不会被静默覆盖；远程新版本另存为冲突副本，重复核对相同冲突会复用副本。
- 下载中断后，已完成文件保留；再次运行重新处理未完成文件，不是字节断点续传。

学校控制登录有效期。此工具会复用自己的登录状态，不能自动完成 MFA，也不承诺永久免认证。只处理你明确选择且有权限的课程。

## 给负责主程序的同学

随包 wheel 为 `unitflow_backend-0.2.0-py3-none-any.whl`，安装后可以在任何目录导入：

```python
from unitflow.adapters.edimension import ScanRunner, Settings, SyncJob

settings = Settings(interactive=False)
job = SyncJob.load(settings.data_dir / "sync-job.json")
result = ScanRunner(settings, job).run_once()
print(result.report.status, result.report.summary)
```

每轮创建新的客户端。只在一个 worker 内使用同步 API；未来界面可用 `threading.Event` 停止 `ScanRunner.watch()`。底层 `SyncClient` 仍可单独调用列课程、预览和同步接口。

本包供项目团队内部验证，不是完整 Unitflow 桌面应用，也不是免 Python 的 exe 安装包。真实学校验证此前覆盖一门课程和 3 份样本；本轮新增流程以离线模拟验证为准，未重新全量下载。原型源码来源授权与学校对外分发规则仍需在公开发布前确认。
