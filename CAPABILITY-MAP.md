# Unitflow 功能地图

状态：完整产品需求草稿中的功能边界，待用户审阅。这里的模块是产品能力索引，不决定实现语言、服务或代码目录。

| Module ID | 产品能力 | 依赖 |
|---|---|---|
| course-materials | eDimension 下载分类、课程周次和个人文档管理 | 无内部依赖 |
| study-content | 知识点、解释、关联、例题及来源 | course-materials |
| learning-records | 学习位置、练习尝试、跳过及待复习记录 | study-content |
| post-class-review | 当周知识点概览与逐点巩固 | study-content，learning-records |
| pre-class-prep | 学习目标、先修检查与预习 | study-content，learning-records |
| homework-guidance | 题意、卡点与分步引导 | study-content，learning-records |
| exam-review | 范围确认、复习与练习反馈 | study-content，learning-records |

依赖方向：course-materials → study-content → learning-records；四个学习模式使用共同的内容与记录能力。具体实施顺序在需求确认后决定。

细则见[中文需求文档](docs/requirements/PRD.zh-CN.md)与[English requirements](docs/requirements/PRD.en.md)。
