# Unitflow 课程扫描下载工具 · 0.3.0 团队试用版

日常使用只需双击根目录的 **启动.cmd**。首次准备、菜单和文件位置见 [使用说明](使用说明.md)；不需要寻找四个不同的启动文件。

电脑需要 Windows x64 Python 3.12、Microsoft Edge，以及首次准备依赖所需的网络。缺少本地环境或包版本不匹配时，启动器自动调用准备流程。准备过程不会登录学校或下载课程。

默认资料在工具目录的 `课程资料/`，私有设置、清单和登录状态在 `.unitflow/edimension/`。默认同时下载 4 份附件，可选 1–5；默认布局为“课程 / 周次或原区域 / 文件”，类型子目录可选。菜单“下载设置”可更改这些选项，不重新选课或访问学校。自动分类按新设置重算；下次同步复制已登记旧文件到新分类位置并保留原件，冲突停止。显式手动分类路径保留。

菜单提供立即同步、课程选择、查看记录、前台定期扫描、下载设置及退出。只有明确启动前台定期扫描后才重复检查；窗口退出即停止，不创建系统任务或开机启动。扫描和分类不调用大模型。会话有效期测试的 Codex 自动跟进仍暂停，与此功能分开。

## 旧记录

没有当前配置时，菜单发现旧 Unitflow 记录会询问是否导入；不会自动搬运。也可运行 `启动.cmd migrate`，默认检查旧 `%LOCALAPPDATA%/Unitflow/edimension`，或用 `--from-data-dir` 指定本人旧 Unitflow 状态目录。导入复制清单登记的课程材料、相应记录及本人旧 Unitflow 专属登录状态，保留原来源，目标必须为空。默认目录改变不会自动迁移旧盘符资料；不读取日常 Edge 登录库，不导入其他原型工具或他人数据。

保存设置使用 schema 2，并兼容读取 schema 1。配置损坏或课程范围为空时停止，不会变成扫描全部课程。

## 给负责主程序的同学

随包 wheel 为 `unitflow_backend-0.3.0-py3-none-any.whl`。准备完成后，可在对应 Python 环境的任意工作目录导入：

```python
from pathlib import Path
from unitflow.adapters.edimension import ScanRunner, Settings, SyncJob

settings = Settings(application_dir=Path("D:/Unitflow"), interactive=False)
job = SyncJob.load(settings.data_dir / "sync-job.json")
result = ScanRunner(settings, job).run_once()
print(result.report.status, result.report.summary)
```

程序入口设置 `UNITFLOW_HOME` 为工具根目录；独立库调用方可明确传 `application_dir`。每轮创建新的客户端，API 在同一个 worker 内使用。底层 `SyncClient` 保留列课程、预览与同步接口；完整接口和构建说明见 [后端 README](services/backend/README.md)。

本包仅供团队内部试用，不是完整桌面应用，也不是免 Python 的 exe。此前真实学校测试覆盖一门课程和 3 份样本；本轮没有重新做学校全量下载。公开分发前仍需确认原型源码来源授权与学校规则。
