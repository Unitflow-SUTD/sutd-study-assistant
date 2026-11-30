# Unitflow · SUTD 学习助手

[English](README.en.md) · [下载 v0.7.0](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/v0.7.0) · [每周目标](https://github.com/Unitflow-SUTD/sutd-study-assistant/milestones) · [任务列表](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues) · [协作入门](CONTRIBUTING.md) · [架构说明](docs/architecture.md)

面向 SUTD 学生的 Windows 学习客户端，先服务 MTD 项目的一门 ML 课程。学生同步或导入课程材料后，可以提出问题、查看有出处的回答并打开原文。

**当前阶段（2026-11-30）：发布候选。** 0.7.0 Windows 免安装预览版已发布，源码在本仓库。还没有在第二台 Windows 电脑上完成安装和功能验收，见[发布候选记录](docs/releases/rc.md)。

## 下载与使用

1. 从 [v0.7.0 Release](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/v0.7.0) 下载 `Unitflow-0.7.0-win-x64.zip`（约 333 MB）。页面上自动生成的 Source code 压缩包不能运行。
2. 完整解压到可写目录，双击 `Unitflow.exe`。Python、Electron 和本地检索模型都已内置。
3. 在「连接管理」中连接学校账号（需要 Microsoft Edge），或在设置中添加已有的课程文件夹。
4. 要使用 AI 问答，在设置中选择服务商和模型，填写自己的 API Key。

只支持 Windows x64。设置和学习记录保存在 `%LOCALAPPDATA%\Unitflow`。

## 0.7.0 包含什么

- **桌面客户端**：Electron 外壳 + 本地 Python 后端，一个压缩包解压即用。
- **课程同步**：连接学校账号，按课程和周下载 eDimension 资料；也可以直接添加本机文件夹。
- **有引用的问答**：在所选课程和周范围内检索，回答附原文引用，点击可打开对应页。后端会拒绝模型编造的引用。
- **引导学习**：课前预习、作业辅导、复习三种模式；收藏练习题并记录自测。
- **本地检索模型**：多语言嵌入模型在本机 CPU 上离线运行。
- **自带 API Key**：通义千问、DeepSeek 或 NewAPI 中转；密钥加密保存在本机。
- **邮件助手**：同步学校邮箱，整理待办。

功能清单和已知问题见 [CHANGELOG](CHANGELOG.md)，实现方式见[架构说明](docs/architecture.md)。10 月方案中的 AnythingLLM 最终没有采用，见 [ADR 0001](docs/decisions/0001-retrieval-engine.md)。

插件、付费订阅、API 转售、扫描件 OCR 和全校课程覆盖不在本次交付范围内。

## 开发者须知

- 应用源码：`backend/`（Python 后端）、`electron/`（桌面外壳）。**前端 TypeScript 源码尚未入库**，所以目前无法从仓库重新构建；`npm run build` 和 `npm start` 都无法正常运行。
- 后端测试：`python -X utf8 -m unittest discover -s backend/tests`（目前只覆盖 TOTP 模块）。
- 本地检索模型的权重不进 Git，获取方法见 [assets/embeddings/README.md](assets/embeddings/README.md)。

## 项目管理

| GitHub 功能 | 我们怎么用 |
|---|---|
| Milestone | 每个开发阶段的目标和截止时间，共 W1–W8 |
| Issue | 一个可验收的任务，包含完成条件、依赖和交付证据 |
| Label | 任务领域、优先级和进行状态 |
| Pull request | 请求队友审阅一次具体修改 |
| `docs/weekly/` | 每周汇报：完成、阻塞、学习内容和下周计划 |

**任务进度以 GitHub Issues 为准。** [`tasks/plan.md`](tasks/plan.md) 只记录任务顺序、依赖和检查点。
每位成员同时进行的任务建议不超过两项；任务分配由团队每周商量，不预设固定负责人。
详细日期、阶段交付与缩减范围顺序见[八周路线图](docs/roadmap.md)。测试与试用的 API 总预算约为 S$100，实际花费逐周记录。

```mermaid
flowchart LR
    A[周会确定本周目标] --> B[从 Milestone 领取 Issue]
    B --> C[建立短期任务分支]
    C --> D[完成一个可演示的小改动]
    D --> E[提交 PR 与证据]
    E --> F[队友审阅后合并]
    F --> G[关闭 Issue 并更新周报]
    G --> A
```

## 重要日期

- 2026-10-14：Kickoff / 导师交流，确认范围。
- 2026-11-11：中期展示，演示可用的核心学习流程。
- 2026-12-02：最终交付软件与汇报。

主办方称项目为八周计划，但从 10 月 14 日到 12 月 2 日只有七周间隔。这里按八次周三活动设置 W1–W8；W8 是最终交付节点，开发与稳定性工作安排在 W7 结束前。详见[排期说明](docs/roadmap.md)。

## 文档导航

- [使用说明](docs/user-guide.md)
- 最终交付：[交付清单](docs/releases/final-handover.md) · [技术汇报要点](docs/demo/final-presentation.md) · [演示脚本](docs/demo/final-script.md) · [后续候选任务](docs/future.md)
- [更新记录 CHANGELOG](CHANGELOG.md)
- [发布候选记录](docs/releases/rc.md)
- [架构说明](docs/architecture.md)与[技术决策记录](docs/decisions/)
- 10 月初版方案（与当前实现不同，仅供参考）：[中文](docs/proposals/SUTD学习助手项目思路与架构_中文版_v0.1.docx) · [English](docs/proposals/SUTD_Study_Assistant_Concept_and_Architecture_EN_v0.1.docx)
- [导师会议模板](docs/meetings/template.md)
- [周报模板](docs/weekly/template.md)
- [技术学习与汇报清单](docs/learning.md)
- [初始任务定义](.github/planning/README.md)

## 数据边界

仓库只保存代码、配置示例和可分享的文档。课程课件、学生作业、登录 Cookie、浏览器配置、模型权重、向量库和真实 API 密钥保存在各自电脑的私有目录。随包的第三方模块来源记录在 `backend/vendor/provenance.json`。

## 当前待完成

- 在第二台 Windows 电脑上安装并验收 0.7.0（#24、#25）。
- 补交前端源码，让版本能从仓库重新构建。
- 补写 [ADR 0001](docs/decisions/0001-retrieval-engine.md) 中放弃 AnythingLLM 的原因。
- 按实际验收结果关闭已完成的 Issue，对照见 [tasks/plan.md](tasks/plan.md#070-源码与任务对照)。
- 评价与用户试用（W6）尚无记录；所有指标目前都是候选目标，不能作为实测成绩引用。
