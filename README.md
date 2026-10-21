# Unitflow · SUTD Study Assistant

Current implementation: **eDimension course downloader 0.3.2**, with an English Windows x64 portable edition and a reusable Python module. The study assistant, campus calendar and complete desktop interface remain planned work.

中文说明：仓库保留当前源码和有效文档；使用与测试指南集中在 `docs/downloader/`，旧版本从 Git 标签查看。

## Use the downloader

Download [the 0.3.2 portable ZIP](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/course-sync-v0.3.2), extract the complete folder and open **Unitflow.exe**. Keep `_internal` beside it. No Python, Node or dependency setup is needed; installed Edge, school connectivity and your normal authentication are required.

Select the courses to process. Downloads are incremental, default to 4 simultaneous attachments (1–5 supported), and use course / week or original area / file, with optional type subfolders. Original school course names and attachment names retain their language.

- [User guide](docs/downloader/USER_GUIDE.md)
- [Test guide](docs/downloader/TESTING.md)
- [Changelog](CHANGELOG.md)

Fresh installations use `Course Materials` beside the EXE, falling back to an existing sibling `课程资料` only when the English path is absent. Saved jobs retain their exact paths. Private settings, profile and session state live under `.unitflow/edimension`. Preserve those directories during updates and share only the pristine release ZIP.

## Develop and integrate

Use **dev.cmd** for source development; it replaces the former `启动.cmd` and the four legacy CMD wrappers. This developer path requires Windows x64 CPython 3.12 and prepares the locked dependencies. Ordinary testers use the portable EXE.

The [backend guide](services/backend/README.md) covers setup, commands, SDK integration, tests and controlled packaging. The public module remains under `services/backend/unitflow/adapters/edimension/`; future features can share one backend runtime.

```text
Unitflow-SUTD/
  README.md, AGENTS.md, CHANGELOG.md
  dev.cmd
  services/backend/    Current module, tests, locks and integration guide
  tools/               Maintained setup, build and experiment tools
  docs/downloader/     Current user and test guides
  docs/requirements/   Current bilingual PRD v0.2 and capability map
  docs/technical/      Current design v0.1 and necessary verification
  docs/decisions/      Accepted architecture decisions
  docs/team/           Collaboration guide
  tasks/               Issue dependencies and delivery checkpoints
  dist/                Local latest trial assets; excluded from Git
```

Historical draft copies, superseded verification snapshots and duplicate top-level guides are removed from the current tree. Git history and immutable release tags retain those versions. This repository cleanup does not replace the published 0.3.2 package.

## Evidence and remaining checks

The [0.3.2 record](docs/technical/verification/2026-10-19-edimension-v0.3.2-english.md) documents 176 passing source tests and controlled frozen-EXE, bundled-driver and fresh Edge `about:blank` checks. The ZIP is about 50 MB and runtime materials about 137 MB. The [earlier live-school record](docs/technical/verification/2026-10-18-edimension-live.md) covers one course and three sample files.

Repository maintenance on 21 October passed **178 source tests** and a fresh isolated portable build. The rebuilt EXE passed English help/menu, offline configuration, bundled-driver startup and a fresh Edge blank-page check. All 39 current Markdown documents passed local-link review. The rebuilt candidate was used only for verification; the published 0.3.2 assets remain unchanged.

A separate clean Windows machine, school-wide full downloads, actual speedup and native password-save/reopen/autofill still need verification. Scanning and downloading make no model calls. Periodic scans run only when explicitly started; the session experiment and model follow-up remain paused.

## Project direction and team

The three planned capabilities are course downloading/organisation, guided study using course and personal materials, and campus information with a verifiable calendar. The accepted direction is Electron/React/TypeScript, a local Python FastAPI backend, SQLite and lightweight RAG. AnythingLLM is optional; Outlook access and other school services need separate authorisation.

See the [current requirements](docs/requirements/README.md), [technical design](docs/technical/README.md), [architecture](docs/architecture.md), [decisions](docs/decisions/README.md) and [contribution guide](docs/team/CONTRIBUTING.md).

Track work in [Issues](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues) and [Milestones](https://github.com/Unitflow-SUTD/sutd-study-assistant/milestones); [tasks/plan.md](tasks/plan.md) records dependencies. Singapore checkpoints: 14 October 2026 kickoff, 11 November midpoint, 2 December final delivery. Owners are agreed by the team. Keep course materials, student records, authentication data, secrets and runtime databases outside Git.
