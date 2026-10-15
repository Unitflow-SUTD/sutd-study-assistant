# Unitflow · SUTD Study Assistant

[中文](README.md) · [Milestones](https://github.com/Unitflow-SUTD/sutd-study-assistant/milestones) · [Issues](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues) · [Roadmap](docs/roadmap.md) · [Contribution guide](CONTRIBUTING.md)

A Windows study application for SUTD students, initially validating requirements with one ML course in the MTD programme. Its three core capabilities are course downloading and organisation; guided preparation, post-class review, homework support and exam revision using course and personal materials; and collection of campus information and exam arrangements from Outlook, eDimension and PDFs for a verifiable calendar.

**Status: complete v0.2 requirements under review, organised into three parts. This repository does not yet contain the application.** See the [bilingual documents and individual parts](docs/requirements/README.md). Technical documentation follows requirements confirmation. The initial delivery ideas below, existing architecture, and task schedule will then need alignment.

## Initial delivery

- A standalone Windows client covering course selection, import, question answering and source access.
- Reuse the AnythingLLM open-source core through a local service for retrieval-augmented generation (RAG). Validate integration and packaging first.
- Bring-your-own model API, with DeepSeek as the initial candidate. Local chat models are optional later work.
- Reuse the existing eDimension sync prototype; retain manual import as a delivery path.
- Campus sources include Outlook email, eDimension information and PDF briefs. Confirmation, reminders and external calendar behaviour remain proposed details in the requirements draft.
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
- [Product capability map](CAPABILITY-MAP.md)
- [English concept and architecture v0.1](docs/proposals/SUTD_Study_Assistant_Concept_and_Architecture_EN_v0.1.docx)
- [Chinese concept and architecture v0.1](docs/proposals/SUTD学习助手项目思路与架构_中文版_v0.1.docx)
- [Weekly report template](docs/weekly/template.md)
- [Mentor meeting template](docs/meetings/template.md)

Keep course files, student submissions, actual emails and calendar records, authentication state, API keys, model weights and vector databases outside Git. Import prototype code incrementally after reviewing it for credentials and local data. Evaluation thresholds are proposed targets, not measured results.
