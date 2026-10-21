# ADR 0004 课程下载便携运行环境

## Status

Accepted · 2026-10-19；当前实现说明更新于 2026-10-21。初次便携产物见[0.3.1 固定标签验收](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.1/docs/technical/verification/2026-10-19-edimension-v0.3.1-portable.md)，当前英文版见[0.3.2 验收](../technical/verification/2026-10-19-edimension-v0.3.2-english.md)。

## Context

0.3.0 starter 需要用户预装 Windows x64 CPython 3.12。团队试用遇到缺少解释器而无法启动，未达到“下载、解压、双击、本人登录、选课下载”的体验。下载功能未来要并入 Unitflow 主程序，应保持模块边界并避免为每项功能重复捆绑运行环境。

## Decision

使用 Windows x64 onedir 便携 ZIP：根目录提供 `Unitflow.exe`，`_internal` 内包含 Python 3.12、Playwright 的 Node 驱动和固定运行依赖。用户无需安装开发环境或首次安装依赖。沿用本机已有的 Edge，不重复捆绑完整浏览器；学校网络及本人认证仍是使用条件。当前 0.3.2 使用英文控制台，完整 GUI 和自动升级另行实现。

资料及私有状态与运行材料分开。新安装资料默认在程序旁的 `Course Materials`；仅在英文目录不存在且已有 `课程资料` 时沿用旧默认，已保存任务始终保留原路径。私有状态在 `.unitflow/edimension`。保留固定的 Unitflow 专属独立 Edge 用户，由 Edge 原生管理密码，不能把“支持保存状态”当作密码自动填充已通过的证据。更新保留同一根目录的用户数据，并整套更新配套 EXE 与 `_internal`；不混用版本，不重新压缩已用目录分发。

Python 公共模块接口继续独立于便携入口；后续多个功能共用一份后端运行环境。当前源码入口为 `dev.cmd`，不作为便携版安装步骤；仓库文档归并后由打包器映射到原有随包文件名。

## Alternatives

继续外部 Python 安装会把配置负担留给测试者。单文件 EXE 更简洁，但 onedir 便于核对依赖、定位缺失文件和后续集成；它也避免每次启动都将整个依赖包解压至临时目录。完整捆绑浏览器增加分发体积，当前接受复用系统 Edge 这一使用条件。

## Consequences

安装包体积主要由公共运行环境和自动化驱动决定，不能以业务源码大小估算。实际 ZIP 大小、离线启动、独立 Edge 启动、依赖及数据边界都需对最终产物单独验证。开发电脑上的源码测试和 0.3.0 starter 安装记录不能代替无外部 Python 的便携程序验收。学校全量下载、密码填充、完整 GUI 和自动升级不在本轮已验证范围；既有会话实验保持暂停。

English summary: ship a Windows x64 one-folder portable downloader with a shared backend-runtime boundary, reuse system Edge, and keep persistent user data separate from replaceable runtime files. Preserve the isolated profile and distinguish accepted design from actual release evidence.

## Sources

[PyInstaller one-folder bundles](https://pyinstaller.org/en/stable/operating-mode.html#bundling-to-one-folder) · [Playwright system Edge support](https://playwright.dev/python/docs/browsers#google-chrome--microsoft-edge)
