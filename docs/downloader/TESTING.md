# Course downloader · Team test guide

Version: **0.3.2, Windows x64 English portable prerelease**. Start with one course you are allowed to access, then expand the selection after the basic checks pass. Scanning, classification and downloading make no language-model calls. The tool creates no system scheduled tasks or automatic Codex follow-ups.

## Prepare and start

1. Download `Unitflow-course-sync-0.3.2-windows-portable.zip`, marked **Pre-release**, from the team's [Releases](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/course-sync-v0.3.2). Extract the complete `Unitflow-course-sync-0.3.2` folder to a writable location such as `D:\Unitflow Trial`. Do not run inside the ZIP or use another person's used application folder.
2. Use **Windows x64** with **Microsoft Edge installed** and access to the school network. Record the Windows, Edge and package versions. **No Python, Node, dependency download or command configuration is required.**
3. Double-click **Unitflow.exe**, keeping the matching `_internal` folder beside it. The product menu, prompts and messages should be in English. School course names and filenames retain their original language. If it asks you to install Python or run pip, record a startup failure; manual dependency installation does not count as a portable-startup pass.
4. Fresh installations default to `Course Materials` beside the EXE. An existing sibling `课程资料` is reused as the default only when `Course Materials` does not exist; if both exist, `Course Materials` takes priority. Saved jobs retain their stored paths. Private state is under `.unitflow/edimension`. See the [user guide](USER_GUIDE.md).

This release preparation does not log into the school for you. Earlier live-school evidence covers one account, one course and three sample downloads. It does not establish that another account or all courses work. Mark any test you have not performed **Not tested**, with the reason.

For an upgrade, follow the [user guide](USER_GUIDE.md): keep the same application root, private state and material directories, and replace the matching program runtime together. The historical 0.3.0 `windows-starter.zip` required external Python; those installation checks do not validate the portable release.

## Test in this order

| Test | Action | What to check |
|---|---|---|
| First start without development tools | On a Windows x64 machine without Python, Node or development tools, extract the original ZIP and open `Unitflow.exe` | Menu works without installing dependencies or editing environment variables. If no such machine was used, mark this Not tested |
| English interface | Follow first-use prompts, then open the saved-job menu, Download settings and View history | Unitflow's own menus, prompts, progress and errors are English; original school content remains unchanged |
| First login and one-course download | Authenticate in the isolated Edge window. Select one course, retain 4 simultaneous downloads and leave type subfolders off, then sync once | Course access and scan succeed; downloaded files open. Record elapsed time and completed/failed counts |
| Save password and reopen | If Edge offers to save your password, choose for yourself. Exit and reopen Unitflow from the same folder | A valid session may be reused. If a password page appears, record whether it fills. If no password page appears, record Not triggered; do not clear login state to manufacture this test |
| Incremental repeat | Without changing files or settings, select **1 — Sync now** again | Existing files open; unchanged content does not repeatedly create duplicates. Record summary and elapsed time |
| Classification | Inspect the downloaded directories. Optionally enable type subfolders in **5 — Download settings** and sync again | Default is course / week or original area / file. `_Unsorted` may be used when evidence is insufficient. The optional type layer adds a folder. Reclassification may retain original files in old locations |
| Five simultaneous downloads | Set simultaneous downloads to 5 in Download settings, still using one course, then sync | No unexpected interruption; files are complete. An incremental scan does not measure full-download speed |
| Cancel and retry | Press `Ctrl+C` during a round with pending downloads. Wait for exit, then restart sync | Completed files remain; another run checks and continues processing. There is no byte-range resumption. Do not open concurrent instances |
| Upgrade path retention | When upgrading an existing installation, retain its root and `.unitflow`, then open Download settings | Saved paths remain exactly as stored, including Chinese or custom paths; no automatic material-folder rename or move occurs |
| Local-edit protection, optional | Back up a recoverable downloaded editable file outside the material folder, edit it and sync again | The local edit is not overwritten. When remote content differs, a conflict and remote copy are retained. Without a suitable sample, mark Not tested; do not edit a unique assignment or course file |

To compare **4 versus 5** simultaneous downloads, use the same course and scope with two separate, empty output folders selected through Download settings. Record file count, total bytes, elapsed time and failures. Do not compare a first download against an incremental check. Network conditions, server limits and caching affect results; no fixed speedup is promised. Restore your preferred long-term folder afterward.

## Login and running habits

Keep the same application folder and `.unitflow` when checking session persistence. Unitflow uses its own isolated Edge profile; do not copy your everyday Edge data. Enter your credentials only on the school page and complete phone verification yourself. Edge handles any password saving or filling.

**Password-save prompts, persistence after exit and later autofill remain unverified in a live school test.** Record the step where they did or did not occur. Do not include your password in feedback.

Use **Sync now** for normal tests. Only menu **4 — Periodic scan** starts repeated scans in the current window. Closing it or pressing `Ctrl+C` stops the tool; sleep pauses activity. There is no need to keep a model running or leave the screen on.

## Feedback

Open an [Issue](https://github.com/Unitflow-SUTD/sutd-study-assistant/issues) for each reproducible problem. Include package version, Windows and Edge versions, steps, expected and actual behavior, fixed error codes or redacted screenshots, elapsed time and completed/failed counts. Mark unperformed checks Not tested rather than Passed.

**Do not upload course attachments, assignments, `.unitflow`, full manifests, browser profiles, cookies, tokens, credentials or screenshots containing student information.** Review local summaries yourself and share only a manually redacted excerpt. Distribute the original release ZIP rather than a used application folder.
