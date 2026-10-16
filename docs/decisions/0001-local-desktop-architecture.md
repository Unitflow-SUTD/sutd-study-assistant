# ADR 0001 本机客户端与服务边界

## Status

Accepted · 2026-10-16

## Context

团队面向 SUTD 学生交付 Windows 独立应用，已有 Python 同步原型。用户确认第一版本机运行、以只安装 Unitflow 为目标，并保留未来云端可行性。

## Decision

采用 Electron 与 React TypeScript 客户端、Python FastAPI 本机业务服务和 SQLite。React 通过受限 preload IPC 调用主进程；主进程通过经过运行令牌保护的 loopback HTTP/SSE 访问后台。模型密钥与学校认证不暴露给普通业务 renderer。业务写入集中在后端。

## Alternatives

Tauri 可行，但增加 Rust、Windows 构建工具链与 sidecar 权限配置。纯网页不能直接复用本机登录、文件和后台行为。团队云端服务会增加账号、隔离和运维工作，因此留待后续。

## Consequences

需打包并管理多个进程，锁定兼容依赖，验证 Windows 安装和异常退出。未来云端仍需身份、数据隔离与来源连接重设计，不能只更换地址。

English summary: accept a local Electron/React/TypeScript client with a Python FastAPI backend and SQLite. Restrict renderer access through typed IPC; protect local HTTP/SSE and centralise business writes. Cloud migration remains a separate identity, data and connector design.

## Sources

[Electron IPC](https://www.electronjs.org/docs/latest/tutorial/ipc)、[FastAPI](https://fastapi.tiangolo.com/features/)、[Tauri prerequisites](https://tauri.app/start/prerequisites/)
