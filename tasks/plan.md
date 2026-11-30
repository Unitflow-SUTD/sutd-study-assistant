# 项目任务计划 / Project task plan

日期：2026-10-14 初稿，2026-11-30 按 0.7.0 源码更新。任务进度统一记录在 [GitHub Issues](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues)。

## 当前状态

八个 Milestones 与 29 项初始任务已创建。下表中的 Wn-nn 是规划 ID，任务标题链接指向实际 GitHub Issue；本页不维护重复进度勾选框。

0.7.0 源码和预览版已发布（PR #32），但截至 2026-11-30 **29 个 Issue 都没有关闭**。各任务在源码中的对应情况见下方[对照表](#070-源码与任务对照)，团队按实际验收结果逐个关闭。

## 关键决定与依赖

- 先确认一门 ML 课程的学生流程，再迁入脱敏原型。
- ~~先验证 AnythingLLM API、分发和模型/embedding 组合，再承诺统一客户端安装体验。~~ 实际改为自建本地后端 + 随包本地嵌入模型，AnythingLLM 未采用，见 [ADR 0001](../docs/decisions/0001-retrieval-engine.md)。
- 手动导入先走通完整问答流程，再连接课程同步。
- 来源与状态跟随材料全程保存；页码无法确认时保留文档级来源并说明限制。
- 本地聊天、插件、收费功能均不影响初版交付。

## 有序任务索引

| 阶段 | 规划 ID | 任务 | 依赖 |
|---|---|---|---|
| W1 | W1-01 | [#1 记录导师反馈并确认第一版范围](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/1) | 无 |
| W1 | W1-02 | [#2 建立既有原型的脱敏迁移清单](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/2) | 无 |
| W1 | W1-03 | [#3 验证 AnythingLLM 核心 API 与分发路径](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/3) | W1-02 |
| W1 | W1-04 | [#4 验证云端聊天与本地 embedding 组合](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/4) | W1-03 |
| W2 | W2-01 | [#5 建立客户端课程选择入口](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/5) | W1-01, W1-03 |
| W2 | W2-02 | [#6 导入一个文本 PDF 并显示处理结果](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/6) | W1-03, W2-01 |
| W2 | W2-03 | [#7 针对已导入材料提问并显示引用](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/7) | W2-02, W1-04 |
| W2 | W2-04 | [#8 从引用打开本机原文](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/8) | W2-03 |
| W3 | W3-01 | [#9 隔离不同课程的材料与问答](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/9) | W2-03 |
| W3 | W3-02 | [#10 显示可追踪的材料索引状态](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/10) | W2-02 |
| W3 | W3-03 | [#11 迁入选课同步适配器](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/11) | W1-02, W3-01 |
| W3 | W3-04 | [#12 修正跨周同名附件的重复判断](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/12) | W3-03 |
| W4 | W4-01 | [#13 让同步材料自动进入可问答流程](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/13) | W3-02, W3-04, W2-04 |
| W4 | W4-02 | [#14 验证 PDF 引用的位置准确性](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/14) | W2-04, W3-02 |
| W4 | W4-03 | [#15 完善核心流程的失败提示与重试](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/15) | W4-01 |
| W4 | W4-04 | [#16 准备 11/11 中期演示与备份](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/16) | W4-01, W4-02 |
| W5 | W5-01 | [#17 整理中期反馈并重排后续任务](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/17) | W4-04 |
| W5 | W5-02 | [#18 明确证据不足与通用解释的回答模式](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/18) | W2-03, W5-01 |
| W5 | W5-03 | [#19 完成 BYOK 密钥的本机配置体验](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/19) | W1-04, W2-01 |
| W6 | W6-01 | [#20 确认小样本对照评价方案](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/20) | W5-01, W5-02 |
| W6 | W6-02 | [#21 记录模型与两种 RAG 流程的对照结果](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/21) | W6-01 |
| W6 | W6-03 | [#22 收集少量 MTD 学生的体验反馈](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/22) | W4-03, W5-03 |
| W6 | W6-04 | [#23 修复试用中影响最大的一个问题](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/23) | W6-03 |
| W7 | W7-01 | [#24 完成第二台 Windows 电脑的安装路径](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/24) | W5-03, W6-04, W1-03 |
| W7 | W7-02 | [#25 冻结发布候选并记录版本](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/25) | W7-01 |
| W7 | W7-03 | [#26 整理中英文技术汇报内容](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/26) | W6-02, W7-02 |
| W7 | W7-04 | [#27 彩排最终演示并准备失败备份](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/27) | W7-02, W7-03 |
| W8 | W8-01 | [#28 提交最终软件与交付清单](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/28) | W7-04 |
| W8 | W8-02 | [#29 记录最终反馈与后续候选任务](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues/29) | W8-01 |

## 0.7.0 源码与任务对照

2026-11-30 按源码整理，**只说明代码里有没有对应实现，不等于验收通过**。关闭 Issue 前，仍需按各 Issue 的「检查方法」实际运行并记录证据。

| Issue | 0.7.0 源码中的对应 | 关闭前还缺 |
|---|---|---|
| #1 导师反馈与范围 | 无代码对应 | 会议记录 |
| #2 脱敏迁移清单 | `backend/vendor/provenance.json` 记录三个模块的来源与哈希 | 脱敏检查记录 |
| #3 AnythingLLM 验证 | 未采用，改为自建后端 | 在 [ADR 0001](../docs/decisions/0001-retrieval-engine.md) 补写原因后可关闭为"不采用" |
| #4 云端聊天 + 本地 embedding | 本地 e5 嵌入 + 通义千问 / DeepSeek / NewAPI 聊天 | 实际运行记录 |
| #5 课程选择入口 | 后端 `/api/scan` 按课程扫描；界面在打包产物中 | Windows 上的操作记录 |
| #6 导入 PDF 并显示结果 | `/api/study/roots`、`/api/study/index` | 同上 |
| #7 提问并显示引用 | `backend/study/model.py`，含引用校验 | 同上 |
| #8 从引用打开原文 | `/api/study/open-source`、`/api/study/page-preview` | 同上 |
| #9 课程隔离 | `workspace_roots.py` 按课程筛选资料，问答限定所选范围 | 跨课程不串资料的测试记录 |
| #10 索引状态 | `GET /api/study/index` 返回索引进度 | Windows 上的操作记录 |
| #11 迁入同步适配器 | `backend/vendor/unitflow/adapters/edimension/` | 真实账号同步记录（不提交课程文件） |
| #12 跨周同名附件 | `planning.py` 按周分文件夹并处理同名文件 | 同名附件的测试记录 |
| #13 同步材料自动可问答 | `download_index.py` 为新下载文件预建索引 | 端到端记录 |
| #14 PDF 引用位置准确性 | 引用带页码；无准确率评估 | 评估记录 |
| #15 失败提示与重试 | 中英文错误提示、`/api/scan/resume` 续扫 | 失败场景测试记录 |
| #16 中期演示 | 仓库中无记录 | 演示记录 |
| #17 中期反馈 | 仓库中无记录 | 反馈记录 |
| #18 证据不足与通用解释 | 提示词要求区分课件与通用知识，通用知识回答不带引用 | 实际回答样例 |
| #19 BYOK 密钥配置 | 设置中填写 API Key，DPAPI 加密保存 | Windows 上的操作记录 |
| #20–#23 评价与试用 | 仓库中无记录 | 评价方案、结果和反馈 |
| #24 第二台电脑安装 | 有免安装 ZIP | 第二台电脑的安装记录 |
| #25 发布候选 | [CHANGELOG](../CHANGELOG.md)、[发布候选记录](../docs/releases/rc.md) | Windows 验收 |
| #26–#29 汇报与交付 | 无 | 汇报材料、彩排、交付清单 |

## 检查点

| 时点 | 检查内容 | 证据记录 |
|---|---|---|
| W1 末 | 核心 API、分发依赖、云端聊天与本地 embedding 路径有证据 | 技术决策文档 |
| W2 末 | 自制材料导入 → 提问 → 回答 → 打开来源 | 周报中的演示记录 |
| 11/11 展示 | 学生核心流程和失败情况可说明 | 中期脚本与导师反馈 |
| W6 末 | 可比设置、实际评分、用户体验、费用与局限有记录 | 评价报告 |
| W7 末 | 第二台电脑安装、固定版本与彩排完成 | 发布候选与彩排记录 |

## 风险与应对

| 风险 | 应对 |
|---|---|
| 核心分发比预期困难 | W1 尽早验证；记录外部安装备选，交由团队与导师确认 |
| 学校登录或同步变化 | 交互登录，保留手动导入路径 |
| 引用无法可靠映射页码 | 标注文档级来源，逐步验证格式支持 |
| 三位成员学习成本高 | 小任务、结对、每周概念复述，留时间余量 |
| 最后阶段时间短 | W7 完成发布候选，12/02 只交付与展示 |

## 待确认

导师实际反馈、组织成员权限、评价方法及演示要求、前端源码何时入库、PR #31 与 `backend/vendor/unitflow` 以哪份为准。当前任务没有固定 Assignee。
