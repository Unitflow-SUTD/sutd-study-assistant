# Unitflow 功能地图

状态：v0.2 产品需求草稿，按团队确认的三大核心整理。模块名称是产品能力索引，不决定实现语言、服务或代码目录。

| 所属部分 | Module ID | 产品能力 | 依赖或关联 |
|---|---|---|---|
| 1 课程资料下载与自动整理 | course-materials | eDimension 下载分类、课程周次、版本及个人文档管理 | 无内部前置模块 |
| 2 学习助手 | study-content | 知识点、解释、关联、例题及来源 | course-materials |
| 2 学习助手 | learning-records | 学习位置、练习尝试、跳过及待复习记录 | study-content |
| 2 学习助手 | post-class-review | 当周知识点概览与逐点巩固 | study-content，learning-records |
| 2 学习助手 | pre-class-prep | 学习目标、先修检查与预习 | study-content，learning-records |
| 2 学习助手 | homework-guidance | 题意、卡点与分步引导 | study-content，learning-records |
| 2 学习助手 | exam-review | 范围确认、复习与练习反馈 | study-content，learning-records |
| 3 学校信息与行程日历 | campus-information | Outlook、eDimension 信息与 PDF brief 的摘要、依据和候选事项 | 可关联资料库中的 PDF，信息收集可独立使用 |
| 3 学校信息与行程日历 | calendar-planning | 候选安排核对、日历、变更与提醒 | campus-information；可关联已确认的个人学习计划 |

学习助手使用资料与共同学习记录。第三部分可以独立收集信息，也可以复用第一部分的资料。学校正式安排与个人学习计划分别标注；学校登录、Outlook 访问与外部日历写入分别定义权限。

三大核心与信息来源已确认，具体日程确认、提醒和外部日历规则仍为建议细则。具体实施顺序在需求确认后决定。

详见[中英文完整需求与分部分入口](docs/requirements/README.md)。
