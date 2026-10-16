# ADR 0002 轻量检索与学习内容缓存

## Status

Accepted · 2026-10-16

## Context

用户确认单安装目标，允许采用现成组件搭建 RAG，不要求集成 AnythingLLM 核心。学习需要课程周次范围、可靠来源与逐点引导。

## Decision

推荐本机解析、FastEmbed CPU 向量化、SQLite 范围过滤与 NumPy 精确评分，再调用用户配置的聊天 API。检索模型与聊天模型分开。先生成知识点概览，逐点生成详解、关联与例题，保存带材料和提示版本的结果。材料变化先标旧内容过时，学生选择更新。AnythingLLM 保留为可选适配器或对照。

## Alternatives

另外安装 AnythingLLM Desktop 可较快复用 API，但不符合当前单安装目标。捆绑自托管 AnythingLLM 源码服务增加 server、collector 与原生依赖的分发工作。云端 embedding 可作为替代，但增加资料外发和另一套服务配置。

## Consequences

需自行评估检索、知识点覆盖、引用支持与例题正确性。首次模型下载、分块长度和打包要验证。更换 embedding 模型需建立新索引版本；SQLite 自身不执行本文的向量评分。

English summary: accept lightweight RAG and on-demand, versioned lesson caching. Use existing parsing and embedding components; own course filtering, evidence and learning flow. Keep AnythingLLM optional and validate retrieval and distribution before claiming functionality.

## Sources

[FastEmbed models](https://qdrant.github.io/fastembed/examples/Supported_Models/)、[AnythingLLM platforms](https://docs.anythingllm.com/installation-desktop/overview)、[Desktop terms](https://docs.anythingllm.com/installation-desktop/terms)
