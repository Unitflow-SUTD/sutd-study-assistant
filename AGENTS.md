# Unitflow project context

- Product: Windows study assistant for SUTD MTD students; first pilot is one ML course.
- Current phase: release candidate. 0.7.0 source is in `backend/` and `electron/`; the portable build is the v0.7.0 pre-release. It has not passed acceptance on a second Windows computer, so describe features as implemented in source, not as verified, until evidence is recorded in `docs/releases/rc.md` or the issue.
- The frontend TypeScript source is not in the repository; the release cannot be rebuilt from Git yet.
- Architecture: Electron shell, local FastAPI backend, own retrieval with a bundled multilingual-e5-small ONNX embedding model, user-supplied chat API keys. AnythingLLM and Ollama are not used; see `docs/decisions/0001-retrieval-engine.md`.
- Tracker: GitHub Issues and W1–W8 milestones. `tasks/plan.md` holds dependencies and links, not a second progress checklist.
- Programme checkpoints: 2026-10-14 kickoff, 2026-11-11 midpoint, 2026-12-02 final delivery. Use Singapore dates.
- Keep assignments advisory until the team names owners.
- Explain architecture and implementation choices so beginners can present them.
- `backend/vendor/` holds copies of team modules; record their sources and hashes in `backend/vendor/provenance.json` when updating them.
- Do not copy course materials, homework, authentication state, secrets, model weights or runtime databases into Git.
- Keep plugin integration, billing, subscriptions and API resale outside the initial delivery.
- Cite official technical sources when recording a consequential choice. Record actual verification evidence separately from targets.
- Use small task branches and focused pull requests. Preserve existing remote history and teammate changes.
