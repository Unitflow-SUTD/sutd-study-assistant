# Unitflow project context

- Product: Windows application with three core capabilities: course downloading and organisation; guided study using course and personal materials; and campus information with a calendar. Four learning modes: preparation, post-class review, homework guidance and exam review. First validation is one ML course for SUTD MTD students; Edge extension is a future entry point.
- Confirmed campus sources: Outlook email, automatically collected eDimension information, and PDF arrangements such as midterm/final dates in course briefs. Access scope, interpretation, reminders and external calendar behaviour remain open. EASE school login, Outlook access and calendar writes are separate permissions. Source content does not authorise replies, registrations, submissions or uploads.
- Current phase: complete product requirements review. See `docs/requirements/PRD.zh-CN.md`, `PRD.en.md` and `CAPABILITY-MAP.md`. C marks confirmed intent; P marks proposed details. Do not claim application functionality exists or treat draft details as approved.
- Current requirements version: v0.2, organised into three parts without a weekly implementation split. Preserve matching IDs and meaning in both languages and the synchronised extracts in `docs/requirements/parts/`. Keep v0.1 as history. Technical design follows the user's requirements review.
- Tracker: GitHub Issues and W1–W8 milestones. `tasks/plan.md` holds dependencies and links, not a second progress checklist.
- Programme checkpoints: 2026-10-14 kickoff, 2026-11-11 midpoint, 2026-12-02 final delivery. Use Singapore dates.
- Keep assignments advisory until the team names owners.
- Explain architecture and implementation choices so beginners can present them.
- Reuse existing sync and AnythingLLM capabilities incrementally after reviewing source and credentials.
- Do not copy course materials, homework, actual emails or calendar records, authentication state, secrets, model weights or runtime databases into Git.
- Client-managed AnythingLLM core, cloud chat and local embeddings remain feasibility decisions until evidence is recorded.
- Keep plugin integration, billing, subscriptions and API resale outside the initial delivery.
- Cite official technical sources when recording a consequential choice. Record actual verification evidence separately from targets.
- Use small task branches and focused pull requests. Preserve existing remote history and teammate changes.
