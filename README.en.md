# Unitflow · SUTD Study Assistant

[中文](README.md) · [Milestones](https://github.com/Unitflow-SUTD/sutd-study-assistant/milestones) · [Issues](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues) · [Roadmap](docs/roadmap.md) · [Contribution guide](CONTRIBUTING.md)

A Windows study application for SUTD students, initially validating requirements with one ML course in the MTD programme. Its three core capabilities are course downloading and organisation; guided preparation, post-class review, homework support and exam revision using course and personal materials; and collection of campus information and exam arrangements from Outlook, eDimension and PDFs for a verifiable calendar.

**Status: modular implementation.** The standalone [eDimension scanning and download module](services/backend/README.md) has a **0.3.2 English Windows x64 portable edition**. Extract the complete folder and open **Unitflow.exe**; no Python installation or first-run dependency setup is required. The machine still needs Edge, access to the school network and the user's own authentication. The module saves course selection, downloads incrementally with 1–5 concurrent attachments (default 4), offers optional type subfolders, and supports explicitly started foreground periodic scans and private run summaries. See the [English user guide](USER_GUIDE.md) and [integration quick start](course-sync-quickstart.zh-CN.md). This is the download function's English console entry; the complete desktop interface and automatic updates remain future work. Original school course names and filenames retain their language.

Runtime files live in `_internal`; updates preserve `.unitflow` and course files under the same application root. Fresh installations default to `Course Materials` beside the EXE, reusing an existing sibling `课程资料` as the default only when `Course Materials` does not exist. If both exist, `Course Materials` takes priority. Saved jobs retain their exact output paths, so upgrades do not automatically rename or move materials. See the [portable-runtime decision](docs/decisions/0004-portable-course-sync-runtime.md).

The [0.3.2 verification record](docs/technical/verification/2026-10-19-edimension-v0.3.2-english.md) documents 176 passing source tests and controlled checks of the English frozen EXE, including all command help, menus, bundled-driver startup, a fresh Edge `about:blank` profile and offline configuration. The ZIP is about 50 MB and runtime files total about 137 MB. A separate clean Windows machine and live-school download checks remain for testers.

Team testers: download `Unitflow-course-sync-0.3.2-windows-portable.zip`, marked **Pre-release**, from [Releases](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/course-sync-v0.3.2) and start with one course using the [English test guide](TESTING.en.md). Share the original ZIP rather than a used folder containing personal state. Earlier [live-school evidence](docs/technical/verification/2026-10-18-edimension-live.md) covers one course and three sample files. A full live-school download and native password save/reopen/autofill remain unverified.

The baseline remains [requirements v0.2](docs/requirements/README.md) and the [bilingual technical design v0.1](docs/technical/README.md). The main architecture direction is confirmed; remaining product P details and runtime feasibility still need alignment.

## Initial delivery

- A standalone Windows client covering course selection, import, question answering and source access.
- Use Electron with React/TypeScript, a local Python FastAPI backend and SQLite. Separate the layers through restricted IPC and local HTTP contracts.
- Assemble lightweight RAG from parsing, embedding and retrieval components. Generate and cache lessons on demand; keep AnythingLLM as an optional adapter or comparison.
- Bring-your-own model API, with DeepSeek as the initial candidate. Local chat models are optional later work.
- Reuse the existing eDimension sync prototype; retain manual import as a delivery path.
- Campus sources include Outlook, eDimension and PDF briefs. Review extracted candidates into an internal calendar and export ICS. School consent for Outlook remains unverified; temporary imports are an accepted fallback.
- Target a single Unitflow installer with initial retrieval-model preparation. Closing the window retains tray operation; explicit exit stops background work. Windows distribution and notification behaviour remain unverified.
- Explicitly identify missing course evidence and label any general explanation separately.
- Deliver an installable product, demonstration, architecture explanation and measured evaluation records.

Plugins, paid subscriptions, API resale, advanced scanned-document OCR and campus-wide coverage are outside this delivery.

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

- [Complete product requirements in Word and Markdown](docs/requirements/README.md)
- [Detailed technical design in Word and Markdown](docs/technical/README.md)
- [Architecture decision records](docs/decisions/README.md)
- [Product capability map](CAPABILITY-MAP.md)
- [English concept and architecture v0.1](docs/proposals/SUTD_Study_Assistant_Concept_and_Architecture_EN_v0.1.docx)
- [Chinese concept and architecture v0.1](docs/proposals/SUTD学习助手项目思路与架构_中文版_v0.1.docx)
- [Weekly report template](docs/weekly/template.md)
- [Mentor meeting template](docs/meetings/template.md)

Keep course files, student submissions, actual emails and calendar records, authentication state, API keys, model weights and vector databases outside Git. Import prototype code incrementally after reviewing it for credentials and local data. Evaluation thresholds are proposed targets, not measured results.
