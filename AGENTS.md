# Unitflow project context

- Product: Windows application with three core capabilities: course downloading and organisation; guided study using course and personal materials; and campus information with a calendar. Four learning modes: preparation, post-class review, homework guidance and exam review. First validation is one ML course for SUTD MTD students; Edge extension is a future entry point.
- Confirmed campus sources: Outlook email, automatically collected eDimension information, and PDF arrangements such as midterm/final dates in course briefs. Access scope, interpretation, reminders and external calendar behaviour remain open. EASE school login, Outlook access and calendar writes are separate permissions. Source content does not authorise replies, registrations, submissions or uploads.
- Current phase: requirements v0.2 and technical design v0.1 review. See `docs/requirements/`, `docs/technical/`, `docs/decisions/` and `CAPABILITY-MAP.md`. C marks confirmed intent; P marks proposed product details. Do not claim application functionality exists or treat all P details as approved.
- Current requirements version: v0.2, organised into three parts without a weekly implementation split. Preserve matching IDs and meaning in both languages and the synchronised extracts in `docs/requirements/parts/`. Keep v0.1 as history. The 2026-10-16 confirmed technical baseline supplements relevant P items; the remaining details are still proposals.
- Tracker: GitHub Issues and W1–W8 milestones. `tasks/plan.md` holds dependencies and links, not a second progress checklist.
- Programme checkpoints: 2026-10-14 kickoff, 2026-11-11 midpoint, 2026-12-02 final delivery. Use Singapore dates.
- Keep assignments advisory until the team names owners.
- Explain architecture and implementation choices so beginners can present them.
- Reuse existing sync and AnythingLLM capabilities incrementally after reviewing source and credentials.
- Do not copy course materials, homework, actual emails or calendar records, authentication state, secrets, model weights or runtime databases into Git.
- Accepted architecture: local Electron/React/TypeScript client, Python FastAPI backend, SQLite and lightweight RAG. Single-installer target with first-use model preparation; on-demand lesson caching; AnythingLLM optional. Preserve cloud migration boundaries. Versions, embedding quality and Windows packaging remain unverified.
- Campus design: MSAL/Graph delegated Mail.Read subject to SUTD policy; temporary email/PDF import fallback; student-selected text may use BYOK models. Internal calendar plus ICS, no external calendar write. Close-to-tray; explicit exit stops background work. Runtime validation is separate from design acceptance.
- Keep plugin integration, billing, subscriptions and API resale outside the initial delivery.
- Cite official technical sources when recording a consequential choice. Record actual verification evidence separately from targets.
- Use small task branches and focused pull requests. Preserve existing remote history and teammate changes.
