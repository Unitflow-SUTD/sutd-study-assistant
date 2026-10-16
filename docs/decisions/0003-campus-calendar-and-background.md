# ADR 0003 学校信息与日历边界

## Status

Accepted · 2026-10-16

## Context

学校信息来源为 Outlook、eDimension 与 PDF brief。用户确认内置日历、文件导出与托盘后台；允许受限时临时导入，并可将选定文本发给自己的模型 API。

## Decision

Outlook 使用 MSAL 与委托 Mail.Read，SUTD 应用注册和同意策略待验证。主进程保护认证缓存，后台只在内存持有短期 Graph token，授权范围与实际采集范围分别说明。提取先生成有依据的候选，由学生确认进入日历。ICS 为导出快照，不承诺双向同步。关闭窗口留托盘；完全退出停止后台，新开时检查遗漏。

## Alternatives

Outlook 日历写入需要额外权限与冲突规则，留作扩展。系统级计划通知可以另行评估；当前不承诺应用完全退出或电脑关机时准时提醒。手动导入不会被记为自动邮箱接入已完成。

## Consequences

需验证学校策略、日期缺失和多来源冲突、人工修正保持、通知条件及重复导入。正式学校安排与个人学习计划分别标注，确认日历不发送邮件、邀请或报名。

English summary: accept read-only Outlook integration subject to school consent, evidence-backed candidate confirmation, internal calendar and ICS export. Keep tray background work; explicit exit stops it. Import is a documented fallback, not proof of automatic access.

## Sources

[Graph permissions](https://learn.microsoft.com/en-us/graph/permissions-reference)、[MSAL Electron](https://learn.microsoft.com/en-us/entra/identity-platform/tutorial-v2-nodejs-desktop)、[iCalendar](https://datatracker.ietf.org/doc/html/rfc5545)
