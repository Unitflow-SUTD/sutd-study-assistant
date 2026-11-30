# 更新记录

本文件记录 Unitflow 每个发布版本的内容。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。日期使用新加坡时间。

## [0.7.0] - 2026-11-30（预发布）

第一个放进本仓库的可运行版本：Windows x64 免安装预览版。发布候选的提交、安装文件和检查记录见 [docs/releases/rc.md](docs/releases/rc.md)。

### 新增

- **桌面外壳**（`electron/`）：Electron 45.3.1 窗口，启动时拉起随包的 Python 后端；关闭窗口后留在系统托盘。
- **学校连接与课程同步**（`backend/school_*.py`、`backend/vendor/unitflow`）：通过 Microsoft Edge 登录窗口连接学校账号，扫描并下载课程资料，支持中断后继续扫描。
- **一次性验证码**（`backend/vendor/unitflow_otp`）：本地保存 TOTP 密钥并生成验证码，配合学校登录使用。
- **邮件助手**（`backend/mail_*.py`、`backend/vendor/mail_assistant`）：连接学校邮箱、同步邮件、从邮件整理待办。
- **学习空间**（`backend/study/`）：
  - 添加本地课程文件夹，建立索引，按关键词和语义检索。
  - 本地语义检索使用随包的量化嵌入模型，版本和 SHA-256 记录在 `assets/embeddings/manifest.json`。
  - 按周范围做课前预习、作业辅导和复习三类引导学习，回答附课件引用。
  - 在程序内预览 PDF 原页；PPT 原样预览需要桌面版 PowerPoint。
  - 收藏练习题并记录自测作答。
- **AI 问答**：用户自行选择服务商（通义千问 DashScope 国际站、DeepSeek，或固定地址的 NewAPI 中转服务 `newapi.omgteam.me`）并填写自己的 API Key。
- **界面语言**：默认英文，可在 Settings → Language 切换为简体中文。

### 已知问题与限制

- 仓库中没有前端 TypeScript 源码，只有打包产物，所以目前无法从本仓库重新构建 0.7.0。
- 打包里不含测试目录。仓库补了 `backend/tests/test_totp.py`（RFC 6238 测试向量），目前后端只有 TOTP 模块有测试；`test:calendar` 测的是不在仓库中的前端代码，已从 `package.json` 删除。
- 模型权重 `model_quantized.onnx` 和 `tokenizer.json` 不放进 Git，只随发布 ZIP 提供。
- 只提供 Windows x64 版本；学校登录窗口依赖 Microsoft Edge。
- `backend/vendor/unitflow` 与 PR #31 中的 `services/backend/unitflow` 是同一模块的两份副本，目录结构尚未统一。
- 还没有在 Windows 上完成启动和功能验证，见 [发布候选记录](docs/releases/rc.md#实际检查结果)。

[0.7.0]: https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/v0.7.0
