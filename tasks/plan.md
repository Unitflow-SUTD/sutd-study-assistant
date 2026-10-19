# 项目任务计划 / Project task plan

本页保留初始方案的任务索引。当前正在审阅[完整产品需求](../docs/requirements/PRD.zh-CN.md)，资料自动下载分类和四种引导学习模式确认后，再对齐此任务清单。

日期：2026-10-14。任务进度统一记录在 [GitHub Issues](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues)。

## 当前实施顺序（2026-10-19）

用户已确认先做可独立使用的 eDimension 自动下载分类模块，再通过同一个调用入口接入 Unitflow。0.3.0 在保存课程选择、前台扫描及脱敏记录之上，补齐统一入口、项目内默认目录、4–5 路并发和旧版分类布局，150 项离线测试通过。本轮按[团队测试指南](../TESTING.zh-CN.md)准备预发布，收集安装、登录与下载反馈；之后才接 FastAPI 与 Electron。见[模块说明](../docs/technical/edimension-module.zh-CN.md)和[快速开始](../course-sync-quickstart.zh-CN.md)。2026-10-18 真实学校验证覆盖此前登录与抽样下载，范围见[验证记录](../docs/technical/verification/2026-10-18-edimension-live.md)；离线测试不等同于新一轮全量学校验收，以下初始任务索引不代表全部已验收。

下方 AnythingLLM 优先、手动导入先行等顺序保留为初始规划记录，已由产品 v0.2、已接受技术决策及上述本轮顺序补充，不是当前下载模块的前置阻塞。

## 当前状态

八个 Milestones 与 29 项初始任务已创建。下表中的 Wn-nn 是规划 ID，任务标题链接指向实际 GitHub Issue；本页不维护重复进度勾选框。

## 关键决定与依赖

- 先确认一门 ML 课程的学生流程，再迁入脱敏原型。
- 先验证 AnythingLLM API、分发和模型/embedding 组合，再承诺统一客户端安装体验。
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

导师实际反馈、组织成员权限、核心具体版本与分发方式、评价方法及演示要求。当前任务没有固定 Assignee。
