# Unitflow · SUTD Study Assistant

[中文](README.md) · [Download v0.7.0](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/v0.7.0) · [Architecture](docs/architecture.md) · [Milestones](https://github.com/Unitflow-SUTD/sutd-study-assistant/milestones) · [Issues](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues) · [Roadmap](docs/roadmap.md) · [Contribution guide](CONTRIBUTING.md)

A Windows study client for SUTD students, starting with one ML course in the MTD programme. Students sync or import course materials, ask questions, inspect supporting citations, and open the original source.

**Status (30 Nov 2026): release candidate.** The 0.7.0 portable Windows preview is published and its source is in this repository. Installation and acceptance on a second Windows computer are still pending; see the [release candidate record](docs/releases/rc.md) (Chinese).

## Download and use

1. Download `Unitflow-0.7.0-win-x64.zip` (about 333 MB) from the [v0.7.0 release](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/v0.7.0). The auto-generated Source code archives cannot run.
2. Extract the whole folder to a writable location and open `Unitflow.exe`. Python, Electron and the local search model are included.
3. Connect your school account in Connections (requires Microsoft Edge), or add an existing course folder in Settings.
4. To use AI answers, choose a provider and model in Settings and save your own API key.

Windows x64 only. Settings and study records are stored in `%LOCALAPPDATA%\Unitflow`.

## What 0.7.0 includes

- **Desktop client**: an Electron shell with a local Python backend, shipped as one portable archive.
- **Course sync**: sign in with a school account and download eDimension materials by course and week, or add a local folder.
- **Cited answers**: retrieval is limited to the selected course and weeks; answers cite the original page, which opens on click. The backend rejects citations to passages the model was not given.
- **Guided study**: preview, homework and review modes; saved practice questions with self-test records.
- **Local search model**: a multilingual embedding model runs offline on the CPU.
- **Bring your own API key**: Qwen, DeepSeek or a NewAPI relay; keys are encrypted on the device.
- **Mail assistant**: syncs the school mailbox and collects to-dos.

See the [CHANGELOG](CHANGELOG.md) (Chinese) for features and known issues, and the [architecture](docs/architecture.md) for how they work. AnythingLLM, planned in October, was not adopted; see [ADR 0001](docs/decisions/0001-retrieval-engine.md).

Plugins, paid subscriptions, API resale, scanned-document OCR and campus-wide coverage are outside this delivery.

## For developers

- Application source: `backend/` (Python backend) and `electron/` (desktop shell). **The frontend TypeScript source is not yet in the repository**, so the release cannot be rebuilt from Git; `npm run build` and `npm start` do not work.
- Backend tests: `python -X utf8 -m unittest discover -s backend/tests` (currently covers the TOTP module only).
- Embedding model weights are not stored in Git; see [assets/embeddings/README.md](assets/embeddings/README.md).

## Remaining work

- Install and accept 0.7.0 on a second Windows computer (#24, #25).
- Commit the frontend source so the release can be rebuilt.
- Record why AnythingLLM was dropped in ADR 0001.
- Close issues that pass acceptance; see the mapping in [tasks/plan.md](tasks/plan.md#070-源码与任务对照).
- No evaluation or pilot results are recorded yet (W6). All metrics remain targets, not measured results.

## Weekly collaboration

Use **Milestones** for W1–W8 delivery goals, **Issues** for tasks, **labels** for area/priority/status, and **pull requests** for reviewing changes. GitHub Issues are the authoritative task tracker. [`tasks/plan.md`](tasks/plan.md) records order, dependencies and checkpoints.

Assignment suggestions are flexible. The team agrees ownership weekly. Each member should normally have at most two tasks in progress. Weekly reports include demonstrated progress, blockers, technical learning and next steps.
The initial API budget for development and pilot use is approximately S$100; record actual spending weekly.

## Programme checkpoints

| Date (Singapore) | Checkpoint |
|---|---|
| 14 Oct 2026 | Kickoff and scope discussion |
| 11 Nov 2026 | Midpoint showcase |
| 2 Dec 2026 | Final product and presentation |

The eight Wednesday sessions span seven weekly intervals. W8 is the final handover checkpoint; implementation and stabilization must finish before it. The detailed roadmap explicitly reflects this shortened final stage.

## Documents

- [User guide](docs/user-guide.md) (Chinese, with an English summary)
- Final delivery (Chinese): [handover checklist](docs/releases/final-handover.md) · [presentation notes](docs/demo/final-presentation.md) (bilingual key points) · [demo script](docs/demo/final-script.md) · [future candidates](docs/future.md)
- [CHANGELOG](CHANGELOG.md) and [release candidate record](docs/releases/rc.md)
- [Architecture](docs/architecture.md) and [decision records](docs/decisions/)
- October concept v0.1 (differs from the current implementation; for reference only): [English](docs/proposals/SUTD_Study_Assistant_Concept_and_Architecture_EN_v0.1.docx) · [Chinese](docs/proposals/SUTD学习助手项目思路与架构_中文版_v0.1.docx)
- [Weekly report template](docs/weekly/template.md)
- [Mentor meeting template](docs/meetings/template.md)

Keep course files, student submissions, authentication state, API keys, model weights and vector databases outside Git. Sources of bundled third-party modules are recorded in `backend/vendor/provenance.json`. Evaluation thresholds are proposed targets, not measured results.
