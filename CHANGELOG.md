# Changelog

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
