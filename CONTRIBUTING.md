# 三人协作入门

## 五个概念

| 名词 | 含义 |
|---|---|
| Repository / 仓库 | 团队共享的代码和文档目录，保存修改历史 |
| Commit / 提交 | 给一次具体修改建立保存点 |
| Branch / 分支 | 为一个任务准备的独立修改空间 |
| Pull request / PR | 请队友查看并讨论你的修改 |
| Issue / 任务 | 记录要解决的问题、验收条件与过程 |

## 每周怎么做

1. 周三交流后确认本周 Milestone，挑选任务并商量负责人。
2. 开始前检查依赖，给 Issue 加 `status:in-progress`；遇到阻塞改为 `status:blocked` 并留言说明需要什么。
3. 从最新 `main` 建任务分支，如 `feature/course-picker` 或 `docs/mentor-notes`。
4. 完成一个小改动后提交并推送，开 PR，在正文写 `Closes #实际任务编号`。
5. 请一位队友审阅；补充实际检查证据后合并，删除已合并的任务分支。
6. 用周报模板记录演示结果、阻塞、花费和学习内容。没完成的任务重新估算，调整 Milestone 并说明原因。

`main` 保存已整合的版本。任务分支尽量在 1–3 天内结束；用 Milestone 表示周次。

## 第一次准备电脑

推荐使用 GitHub Desktop 或 Git 命令行。连接组织并获得仓库权限后，克隆仓库；Git 提交身份使用自己的名称与 GitHub 提供的隐私邮箱。不要把密码或令牌写进命令、截图、代码和群聊。

下面的命令示例假设仓库已创建，并已完成 Git 登录与身份配置：

```powershell
git clone https://github.com/Unitflow-SUTD/sutd-study-assistant.git
cd sutd-study-assistant
git switch -c docs/my-first-update
# 修改一份文档后，只暂存这次要提交的文件
git add docs/meetings/2026-10-14.md
git diff --staged
git commit -m "docs: record kickoff decisions"
git push -u origin docs/my-first-update
```

在 GitHub 点 **Compare & pull request**，说明修改原因和关联 Issue。示例中的会议文件需要先按模板创建。

## 一项任务怎样算完成

- Issue 中的验收条件有对应证据，如操作记录、截图、日志摘要或文档链接。
- PR 说明修改原因、影响和实际检查结果；未执行的检查明确写出。
- 队友能按说明理解或复现结果，相关使用说明已更新。
- 提交内容只包含可分享的代码与文档；现有原型中的真实密钥先移出代码再迁入。

## 建议分工，可轮换

| 成员背景 | 初期适合尝试 | 每周共同参与 |
|---|---|---|
| 发起人 | 用户流程、方案讲解、客户端原型、导师反馈整理 | 演示、代码阅读与任务拆分 |
| 有嵌入式经验的队友 | 本地服务启动、异常处理、打包与运行环境 | 解释系统边界，帮助审阅 |
| 初学队友 | 导入体验、示例问题、文档与体验记录 | 跟做一个小功能，演示自己的成果 |

这些是学习路径建议。Issue 的 Assignee 由团队实际认领后填写；重要模块建议两人结对，避免只有一人了解。

## 参考

- [GitHub Flow](https://docs.github.com/en/get-started/using-github/github-flow)
- [Milestones](https://docs.github.com/en/issues/using-labels-and-milestones-to-track-work/about-milestones)
- [创建 Issue](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/creating-an-issue)
