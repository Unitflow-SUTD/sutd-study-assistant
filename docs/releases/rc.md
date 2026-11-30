# 发布候选记录

对应任务：#25（W7-02 冻结发布候选并记录版本）。每次冻结新的发布候选时，在本文件顶部追加一节。

## 0.7.0（2026-11-30）

### 版本对应关系

| 项目 | 内容 |
| --- | --- |
| 版本号 | `0.7.0`（`package.json`） |
| Git Tag | [`v0.7.0`](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/v0.7.0)，预发布 |
| 对应提交 | `dcd3c7f`，分支 `feature/unitflow-desktop-0.7.0`，PR #32 |
| 安装文件 | Release 附件 `Unitflow-0.7.0-win-x64.zip`（约 333 MB，解压后约 780 MB） |
| 校验文件 | Release 附件 `SHA256SUMS`（ZIP 的 SHA-256）；包内 `SHA256SUMS.txt`（4377 个文件） |
| 运行环境 | Windows x64；Electron 45.3.1，Python 3.12.14（均随包提供） |
| 构建时间 | 2026-11-29 17:25 UTC |

打包时记录的本地提交 `a1927f8` 从未推送，构建时还有未提交的修改。`dcd3c7f` 的源码复制自校验通过的打包，所以以 `dcd3c7f` 作为本版本的共享源码记录。

### 使用说明

安装和首次使用步骤写在 [v0.7.0 Release 页面](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/v0.7.0)：

1. 下载 ZIP，完整解压到可写目录，双击 `Unitflow.exe`。
2. 在 Settings → Language 中可切换为简体中文。
3. 在「连接管理」中连接学校账号（需要 Microsoft Edge），或在设置中添加已有的课程文件夹。
4. 要使用 AI 问答，在设置中选择服务商和模型并填写自己的 API Key。

设置和学习记录保存在 `%LOCALAPPDATA%\Unitflow`。从托盘菜单选择 Quit Unitflow 才会完全退出。

### 包含的功能与已知问题

见 [CHANGELOG.md](../../CHANGELOG.md#070---2026-11-30预发布)。

### 实际检查结果

| 检查 | 状态 | 结果 |
| --- | --- | --- |
| 用包内 `SHA256SUMS.txt` 校验全部文件 | 已执行 | 4377 个文件全部一致 |
| 扫描源码中的密钥、Token、私钥、学号和邮箱 | 已执行 | 只找到 `example.invalid` 占位邮箱 |
| 远程 ZIP 与本地 ZIP 对比 | 已执行 | 大小和 SHA-256 一致 |
| 在 Windows 上启动程序 | **未执行** | 需要队友在 Windows 电脑上验证 |
| 运行后端测试 | 部分执行 | 打包中不含测试；仓库补了 `backend/tests/test_totp.py`，在 macOS 上用 Python 3.14.5 运行，9 个测试全部通过。尚未在 Windows 和随包的 Python 3.12.14 上运行 |
| 从仓库源码重新构建 | **未执行** | 缺少前端源码，目前做不到 |

### 冻结前还需团队确认

- [ ] 有队友在 Windows 上按使用说明启动成功，并在 #25 评论中记录结果。
- [ ] 前端源码由开发电脑补交，或明确记录为本版本的限制。
- [x] 更新 `AGENTS.md` 和 README 中「概念与规划阶段」的表述，并把架构文档改为实际实现（2026-11-30）。
- [ ] 在 [ADR 0001](../decisions/0001-retrieval-engine.md) 补写放弃 AnythingLLM 的原因。
