# Unitflow 0.7.0 使用说明

适用版本：0.7.0 Windows x64 免安装预览版。对应任务：#24。

> 本说明根据发布说明和源码整理，**还没有在第二台 Windows 电脑上按步骤实测**。标有「待实测」的数值，请完成 #24 时填写。

## 1. 运行要求

| 项目 | 要求 |
|---|---|
| 系统 | Windows x64（不支持 macOS、Linux、ARM 版 Windows 原生运行） |
| 磁盘空间 | 下载约 333 MB，解压后约 780 MB；索引和学习记录另占空间（待实测） |
| 浏览器 | 连接学校账号和邮箱需要 Microsoft Edge（Windows 自带） |
| 可选 | 桌面版 PowerPoint：按原样预览 PPT 时需要；没有时可先把讲义导出为 PDF |
| 网络 | 课程同步和 AI 问答需要联网；本地检索可离线 |
| 模型 API | AI 问答需要自己的 API Key（通义千问国际站、DeepSeek 或 NewAPI 中转） |

Python、Electron 和本地检索模型都已内置，不需要另外安装。

## 2. 下载与启动

1. 打开 [v0.7.0 Release](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/v0.7.0)，下载 **Unitflow-0.7.0-win-x64.zip**。页面上的 Source code 压缩包不能运行。
2. （可选）校验下载：在 PowerShell 中运行 `Get-FileHash Unitflow-0.7.0-win-x64.zip`，结果应与附件 `SHA256SUMS` 一致。
3. **完整解压**到一个可写目录，例如 `D:\Apps\Unitflow`。不要直接在压缩包里双击运行。
4. 双击 `Unitflow.exe`。首次启动时间：待实测。
5. 首次启动是英文界面，可在 **Settings → Language** 切换为简体中文。

关闭窗口后程序会留在系统托盘。要完全退出，在托盘图标上右键选择 **Quit Unitflow**。

## 3. 准备课程资料（二选一）

**方式 A：连接学校账号自动下载**

1. 打开「连接管理」，填写完整的 SUTD 学校邮箱和密码。
2. 在弹出的 Edge 登录窗口中完成学校登录和多重验证。
3. 选择要同步的课程和保存位置，开始扫描下载。资料按「课程 / 周」归档。中断后可以继续扫描。

**方式 B：使用已有文件夹**

在设置中添加已有的课程文件夹。支持 PDF、PPTX、DOCX、TXT、MD。扫描件 PDF 中的图片文字不会自动识别（没有 OCR）。

添加后程序会建立索引。索引完成前，问答可能找不到资料。

## 4. 配置 AI 问答

1. 打开设置，选择服务商和模型，填写自己的 API Key，然后开启回答模型。
2. API Key 用 Windows 账户加密保存在本机，只发给对应服务商。
3. 提问时，问题和检索到的课件片段会发送给你选择的服务商。

## 5. 学习与提问

1. 选择课程和周范围，选择学习任务：课前预习、作业辅导或复习。
2. 提问后，回答下方会附原文引用。点击引用可打开对应页。
3. 只用通用知识回答时，界面会明确标出，不附课件引用。
4. 可以收藏练习题，之后自测并记录作答。

## 6. 数据位置与卸载

| 内容 | 位置 |
|---|---|
| 程序 | 你解压的目录 |
| 设置、索引、学习记录、加密的密钥 | `%LOCALAPPDATA%\Unitflow` |
| 课程文件 | 你选择的保存位置 |

**卸载：** 先从托盘退出 Unitflow，再删除程序目录。如果不再需要设置和记录，也删除 `%LOCALAPPDATA%\Unitflow`。课程文件不会被自动删除。

## 7. 常见问题

| 提示 | 原因与处理 |
|---|---|
| The bundled runtime is missing… | 压缩包没有完整解压。重新完整解压后再打开 `Unitflow.exe` |
| 本地服务启动超时 / 无法启动本地服务 | 关闭 Unitflow（托盘中退出）后重新打开；仍失败时记录错误并反馈 |
| 请输入完整的 SUTD 学校邮箱 | 填写完整邮箱地址，而不是只填用户名 |
| API Key 无效、地区不匹配或没有模型访问权限 | 检查 Key 是否正确；通义千问需使用国际站（新加坡）的 Key |
| API Key 无法在当前 Windows 账户解密 | 换了电脑或 Windows 账户。重新填写并保存 Key |
| 本机未能启动 PowerPoint | 安装桌面版 PowerPoint，或把课件另存为 PDF |
| 该资料没有可提取文字 | 扫描件或图片，程序无法读取其中文字 |

## 8. 已知限制

见 [CHANGELOG](../CHANGELOG.md#070---2026-11-30预发布) 中的「已知问题与限制」。

---

## English summary

Windows x64 only. Download **Unitflow-0.7.0-win-x64.zip** from the [v0.7.0 release](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/v0.7.0), extract the whole folder and open `Unitflow.exe`. Connect your school account in Connections (requires Microsoft Edge) or add a course folder in Settings. For AI answers, choose a provider and model in Settings and save your own API key. Data lives in `%LOCALAPPDATA%\Unitflow`; to uninstall, quit from the tray and delete the program folder and, optionally, that data folder. These steps have not yet been verified on a second Windows computer.
