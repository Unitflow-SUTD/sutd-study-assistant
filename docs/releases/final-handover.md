# 最终交付清单 / Final handover

对应任务：#28。交付日期：2026-12-02（新加坡）。

**交付前逐项打开链接核对**，把「状态」改为实际结果。只交付已经准备好的版本；没完成的写进「剩余限制」，不要标成完成。

## 交付物

| # | 交付物 | 位置 | 状态（2026-11-30） |
|---|---|---|---|
| 1 | 软件安装包 | [v0.7.0 Release](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/v0.7.0)：`Unitflow-0.7.0-win-x64.zip` + `SHA256SUMS` | 已发布（预发布）；Windows 验收未完成 |
| 2 | 对应源码 | Tag `v0.7.0` → 提交 `dcd3c7f`，已合并进 `main` | 已完成；缺前端源码 |
| 3 | 使用说明 | [docs/user-guide.md](../user-guide.md)、Release 页面 | 初稿；未在第二台电脑实测 |
| 4 | 更新记录与已知问题 | [CHANGELOG.md](../../CHANGELOG.md) | 已完成 |
| 5 | 架构说明 | [docs/architecture.md](../architecture.md)、[ADR 0001](../decisions/0001-retrieval-engine.md) | 已完成；ADR 原因待补 |
| 6 | 技术汇报 | [docs/demo/final-presentation.md](../demo/final-presentation.md) + 【待填写：幻灯片链接】 | 要点初稿；待三人补充 |
| 7 | 演示脚本与备用录屏 | [docs/demo/final-script.md](../demo/final-script.md) + 【待填写：录屏链接】 | 脚本初稿；未彩排，未录屏 |
| 8 | 评价记录 | 【待填写】（#20、#21） | **无记录** |
| 9 | 发布候选记录 | [docs/releases/rc.md](rc.md) | 已完成；Windows 验收未完成 |

## 版本一致性核对

| 检查 | 结果 |
|---|---|
| Release 附件 ZIP 的 SHA-256 与 `SHA256SUMS` 一致 | 已核对（2026-11-30，见 PR #32） |
| Tag `v0.7.0` 指向 `dcd3c7f`，且该提交在 `main` 历史中 | 已核对（2026-11-30） |
| 演示用的就是这个 ZIP | 【待填写】 |
| 是否把 Release 从「预发布」改为正式版 | 【待团队决定】；建议 Windows 验收通过后再改 |

## 实际交付记录

| 项目 | 内容 |
|---|---|
| 实际交付时间 | 【待填写】 |
| 交付对象与方式 | 【待填写】 |
| 交付人 | 【待填写】 |

## 剩余限制

- 只支持 Windows x64。
- 前端 TypeScript 源码未入库，无法从仓库重新构建。
- 没有 OCR；按原样预览 PPT 需要桌面版 PowerPoint。
- 后端只有 TOTP 模块有自动化测试。
- 没有评价和学生试用的实测记录。
- 【待填写：交付当天确认的其他问题】
