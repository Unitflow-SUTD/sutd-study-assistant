# Changelog

## 0.3.2 — 2026-10-19

- 提供英文 Windows 便携包 `Unitflow-course-sync-0.3.2-windows-portable.zip`，完整解压后双击 `Unitflow.exe`，无需安装 Python 或准备依赖。
- 工具菜单、提示、进度、命令帮助和公开错误改为英文；学校课程名、原始附件名和课程内容保留原语言。随包加入[英文使用说明](USER_GUIDE.md)、[英文测试指南](TESTING.en.md)和[英文更新记录](CHANGELOG.en.md)。
- 新安装默认资料目录为程序旁的 `Course Materials`；仅在 `Course Materials` 不存在时沿用已有同级 `课程资料`；两者均存在时优先英文目录。已保存任务保留准确原路径，不自动改名或搬动资料。
- 沿用已有选课、增量下载、1–5 路并发、分类、记录、显式前台扫描和可复用模块接口。本轮没有新增学校全量下载、永久登录或密码自动填充通过的声明；实际发布产物与验收范围见[本版 Release](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/course-sync-v0.3.2)。

## 0.3.1 — 2026-10-19

- 增加 Windows x64 便携 ZIP：`Unitflow-course-sync-0.3.1-windows-portable.zip`，完整解压后通过 `Unitflow.exe` 启动。
- 随包提供 Python 3.12、Playwright/Node 及固定下载依赖，用户无需安装 Python、输入配置命令或首次运行 pip。继续使用本机已有的 Edge，需要正常学校网络及本人认证。
- 程序运行材料放在 `_internal`，课程资料和私有 `.unitflow` 保持在程序旁边，供后续主程序集成沿用。更新时保留用户数据并整套更换配套运行材料；自动升级和可视化界面留待后续。
- 保留已有选课、并发下载、分类和记录接口。源码开发入口 `启动.cmd` 继续兼容，0.3.0 starter 的验证记录保留为历史，不作为本版免配置运行的证据。

本版便携包的实际体积和验收范围见[便携版验收记录](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.1/docs/technical/verification/2026-10-19-edimension-v0.3.1-portable.md)。本轮不新增真实学校全量下载或密码自动填充通过的声明；测试顺序见[测试指南](TESTING.zh-CN.md)。

## 0.3.0 — 2026-10-19

首次面向团队分发的预发布版；此前版本未作为团队 GitHub Release 分发。

- 统一为根目录 `启动.cmd`，集中选课、同步、设置和记录；首次缺少环境时引导准备。
- 资料默认保存在工具目录下的 `课程资料`，私有状态默认位于 `.unitflow/edimension`，从其他工作目录启动也保持一致。
- 默认 4 路下载，设置允许 1–5 路；分类默认恢复“课程 / 周次或原区域 / 文件”，类型子目录可选。
- 可单独修改下载设置，保留课程选择；兼容旧任务配置，显式导入旧 Unitflow 记录时保留来源。
- 自动分类重新计算，旧布局文件复制后保留原件；保留本地修改保护、远程冲突副本和取消能力。
- 随包提供使用说明、测试指南和更新记录；150 项离线测试及实际启动包安装验证通过，本轮未新增真实学校全量下载验证。此前模块证据见[验收记录](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.0/docs/technical/verification/2026-10-19-edimension-v0.3.md)，本轮最终分发产物与检查见[团队发布记录](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.0/docs/technical/verification/2026-10-19-team-trial-release.md)。

继续使用 Unitflow 专属的独立 Edge 状态。首次保存密码与退出后自动填充仍待真实验证，不承诺登录永久有效。试用步骤与反馈范围见 [测试指南](TESTING.zh-CN.md)。

## 0.2.0 — 2026-10-18

- 将课程扫描下载封装为可复用 Python 模块及中文命令入口，保存本人选课和输出位置。
- 提供单次与显式前台定期扫描、增量核对、下载校验、本地修改保护和私有结果摘要。
- 提供 wheel 与 Windows 启动 ZIP，85 项离线测试通过；记录当时单门课程发现及 3 份样本下载的真实验证范围。

所有日期均为新加坡日期。历史验收记录保留各自版本的实际证据，不代表后续每个版本均重新进行学校实测。
