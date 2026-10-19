# Unitflow · SUTD 学习助手

[English](README.en.md) · [每周目标](https://github.com/Unitflow-SUTD/sutd-study-assistant/milestones) · [任务列表](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues) · [协作入门](CONTRIBUTING.md) · [架构概念](docs/architecture.md)

面向 SUTD 学生的 Windows 学习应用，先以 MTD 项目的一门 ML 课程验证需求。三大核心是：课程资料下载与自动整理；根据课程资料和个人文档提供预习、课后巩固、作业引导与考前复习；收集 Outlook、eDimension 和 PDF 中的学校信息与考试安排，整理为可核对的日程。

**当前阶段：分模块实施。** [eDimension 自动扫描下载模块](services/backend/README.md) 已进入 0.3.0 团队试用版，日常只需双击根目录 **启动.cmd**，首次缺环境会引导准备。支持保存选课、增量同步、1–5 份附件同时下载（默认 4）、可选类型子目录、显式前台定期扫描及每轮记录；默认资料和私有状态均位于工具目录。使用见[使用说明](使用说明.md)，主程序接入见[快速开始](course-sync-quickstart.zh-CN.md)。此前真实学校测试覆盖单课扫描和 3 份抽样文件，范围见[真实验证记录](docs/technical/verification/2026-10-18-edimension-live.md)；本轮离线验收不扩大为学校全量验证。完整桌面应用仍在后续实施范围。

本次 150 项离线测试及实际启动包安装检查通过，最终团队测试包、检查范围与产物散列见[预发布记录](docs/technical/verification/2026-10-19-team-trial-release.md)；此前模块证据见 [0.3.0 验收记录](docs/technical/verification/2026-10-19-edimension-v0.3.md)。

队友试用：在 [Releases 下载团队预发布 ZIP](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases)，按 [测试指南](TESTING.zh-CN.md) 从一门课开始；不要分发已经使用过、含个人状态的工具目录。

需求基线为[产品需求 v0.2](docs/requirements/README.md)和[技术设计 v0.1](docs/technical/README.md)。团队已确认主要技术方向，具体产品 P 细则与运行可行性仍需逐项对齐。

## 第一版交付

- Windows 独立客户端，统一完成课程选择、材料导入、问答与来源查看。
- Electron 与 React TypeScript 客户端，Python FastAPI 本机后端，SQLite 保存业务记录；前后端通过受限 IPC 与本机 HTTP 接口协作。
- 用现成解析、embedding 和检索组件搭建轻量 RAG，逐点按需生成并缓存学习内容；AnythingLLM 保留为可选适配器或对照。
- 用户自行配置模型 API，DeepSeek 为默认候选；本地聊天模型为后续可选能力。
- 复用已有 eDimension 同步原型，保留手动导入作为可交付路径。
- 学校信息来源包括 Outlook、eDimension 与 PDF brief；采用候选核对、内置日历及 ICS 导出。Outlook 授权待学校验证，受限时允许临时导入。
- 以只安装 Unitflow 为目标，允许首次准备检索模型；关闭窗口留托盘，明确退出停止后台。实际 Windows 分发和通知行为待验证。
- 材料证据不足时明确提示；通用解释需要单独标注。
- 交付可安装软件、演示、架构说明与实际评估记录。

插件、付费订阅、API 转售、复杂扫描件 OCR 和全校课程覆盖留待后续讨论。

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

- [完整产品需求 中英文 Word 与 Markdown](docs/requirements/README.md)
- [详细技术文档 中英文 Word 与 Markdown](docs/technical/README.md)
- [技术决策记录](docs/decisions/README.md)
- [产品功能地图](CAPABILITY-MAP.md)
- [中文版完整初稿](docs/proposals/SUTD学习助手项目思路与架构_中文版_v0.1.docx)
- [English concept and architecture](docs/proposals/SUTD_Study_Assistant_Concept_and_Architecture_EN_v0.1.docx)
- [导师会议模板](docs/meetings/template.md)
- [周报模板](docs/weekly/template.md)
- [技术学习与汇报清单](docs/learning.md)
- [初始任务定义](.github/planning/README.md)

## 数据边界

仓库只保存代码、配置示例和可分享的文档。课程课件、学生作业、真实邮件和日历记录、登录 Cookie、浏览器配置、模型权重、向量库和真实 API 密钥保存在各自电脑的私有目录。已有原型将在脱敏审查后逐步迁入。

## 当前待确认

Windows 单安装体验、SUTD 的 Outlook 接入政策、解析和跨语言检索效果、模型调用成本及导师的评价标准。技术共识与待验证事项见技术文档；所有指标目前都是候选目标，不能作为实测成绩引用。
