# Outlook DOM 采集器来源

`core.js` 和 `outlook-dom.js` 是相邻 `email-assistant-api/browser-extension` 的原样副本，SHA256 见 `provenance.json`。

使用 `python tools/vendor_mail_collector.py` 更新。不要直接修改副本；客户端专用行为放在 `electron/mail-browser.cjs`。

客户端在注入源码时适配已实测的中文 Outlook：邮件列表与阅读区分别支持“跳到邮件列表-region”和“跳到邮件-region”，收件箱选中标签支持“已选择”。适配位于 `electron/mail-browser.cjs`，不改页面 DOM 或上述原样副本；`provenance.json` 中的 SHA256 仍对应同学项目的原始文件。离线 Electron 回归同时覆盖英文、中文与正文/邮件列表中的伪收件箱标签。

内置邮箱只调用纯 DOM 检查与当前邮件读取函数，不包含扩展的点击遍历、后端发送或 AI 调用。
