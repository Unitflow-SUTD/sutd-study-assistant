# Unitflow 课程扫描下载工具 · 0.3.1 便携版与模块接入

团队测试使用 `Unitflow-course-sync-0.3.1-windows-portable.zip`：完整解压后双击 **Unitflow.exe**。菜单和文件位置见[使用说明](使用说明.md)，验证步骤见[测试指南](TESTING.zh-CN.md)。

便携包自带 Python 3.12、Playwright/Node 和下载依赖，用户无需安装开发环境或运行配置命令。电脑仍需 Windows x64、已安装的 Microsoft Edge、学校网络及本人认证。`Unitflow.exe` 与完整 `_internal` 必须保留在同一目录；更新时保留该根目录中的 `.unitflow` 和资料，用同一版本的运行材料整套替换。GUI 和自动升级不在本轮范围。

默认资料在工具目录的 `课程资料/`，私有设置、清单和登录状态在 `.unitflow/edimension/`。默认同时下载 4 份附件，可选 1–5；默认布局为“课程 / 周次或原区域 / 文件”，类型子目录可选。菜单“下载设置”可更改这些选项，不重新选课或访问学校。自动分类按新设置重算；下次同步复制已登记旧文件到新分类位置并保留原件，冲突停止。显式手动分类路径保留。

菜单提供立即同步、课程选择、查看记录、前台定期扫描、下载设置及退出。只有明确启动前台定期扫描后才重复检查；窗口退出即停止，不创建系统任务或开机启动。扫描和分类不调用大模型。会话有效期测试的 Codex 自动跟进仍暂停，与此功能分开。

## 旧记录

没有当前配置时，菜单发现旧 Unitflow 记录会询问是否导入；不会自动搬运。开发者也可运行 `Unitflow.exe migrate`，默认检查旧 `%LOCALAPPDATA%/Unitflow/edimension`，或用 `--from-data-dir` 指定本人旧 Unitflow 状态目录。导入复制清单登记的课程材料、相应记录及本人旧 Unitflow 专属登录状态，保留原来源，目标必须为空。默认目录改变不会自动迁移旧盘符资料；不读取日常 Edge 登录库，不导入其他原型工具或他人数据。

保存设置使用 schema 2，并兼容读取 schema 1。配置损坏或课程范围为空时停止，不会变成扫描全部课程。

## 给负责主程序的同学

下载逻辑继续作为 Python 模块供主程序调用；便携 EXE 是此模块的独立入口。以后多个功能应共用一份后端运行环境，不给每个功能各带一份 Python。便携包中的 `_internal` 用于运行，不作为开发环境或跨版本公共接口。

源码开发仍保留根目录 `启动.cmd`；这条开发路径需要 Windows x64 CPython 3.12，按固定锁准备依赖。另行构建的 `unitflow_backend-0.3.1-py3-none-any.whl` 可安装到主程序自己的环境，并从任意工作目录导入：

```python
from pathlib import Path
from unitflow.adapters.edimension import ScanRunner, Settings, SyncJob

settings = Settings(application_dir=Path("D:/Unitflow"), interactive=False)
job = SyncJob.load(settings.data_dir / "sync-job.json")
result = ScanRunner(settings, job).run_once()
print(result.report.status, result.report.summary)
```

程序入口以自身根目录定位数据，不依赖当前工作目录；源码启动器设置 `UNITFLOW_HOME`，独立库调用方可明确传 `application_dir`。每轮创建新的客户端，API 在同一个 worker 内使用。底层 `SyncClient` 保留列课程、预览与同步接口；完整接口和构建说明见[仓库中的后端 README](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.1/services/backend/README.md)。

本包仅供团队内部试用，不是完整桌面应用。此前真实学校测试覆盖一门课程和 3 份样本；本轮便携封装没有重新做学校全量下载，密码保存及自动填充仍待真实验证。公开分发前仍需确认原型源码来源授权与学校规则。
