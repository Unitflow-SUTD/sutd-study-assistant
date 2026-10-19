# Unitflow course downloader · 0.3.2 English portable edition

Extract the complete folder and double-click **Unitflow.exe**. The English console guides you through school login, course selection and downloading. Python and the download dependencies are included: **no Python installation, setup commands or first-run dependency installation is required**. Scanning, classification and downloading do not call a language model.

For your first trial, follow the [test guide](TESTING.en.md) with one course before selecting more. Version changes are in the [changelog](CHANGELOG.en.md).

## First use

1. Download `Unitflow-course-sync-0.3.2-windows-portable.zip` and extract the entire `Unitflow-course-sync-0.3.2` folder to a writable location, such as `D:\Unitflow`. Do not run it inside the ZIP.
2. Use **Windows x64** with **Microsoft Edge installed** and a network that can reach the school. The package uses the installed Edge browser.
3. Double-click **Unitflow.exe**. Keep the complete matching `_internal` folder beside it; the EXE alone cannot run. This release uses an English console menu. A graphical desktop interface is planned separately.
4. Follow the prompts to choose a download folder and courses. When authentication is needed, complete your own password and phone verification on the school page opened by Unitflow.
5. Save the selection, then enter `d` to download immediately or press Enter to save only. Later, use **Download settings** to change the folder, concurrency or type subfolders without selecting courses again.

The tool only processes courses you select. Course names, attachment names and other school content retain their original language.

If older Unitflow records are detected, the tool offers to import them, configure again or exit. Import happens only after you choose it, preserves the source, and requires empty destination directories. It copies only materials registered in the old Unitflow manifest, associated records and your old Unitflow browser state. The tool does not automatically relocate files from an older drive or read your everyday Edge profile.

## Everyday menu

After you save a course selection, the menu offers:

| Choice | Action |
|---|---|
| 1 — Sync now | Scan and download once using the saved selection and settings; Enter also selects this |
| 2 — Change courses | Change which courses to download |
| 3 — View history | Read local scan summaries |
| 4 — Periodic scan | Repeatedly check in the current console window |
| 5 — Download settings | Change the folder, simultaneous downloads or type subfolders |
| 0 — Exit | Close the tool |

The default is **4** simultaneous attachments; settings allow **1–5**. The default layout is **course / week or original area / file**. Type subfolders are optional. When there is insufficient evidence for classification, a file may retain its original area or use `_Unsorted`; unknown types use `Others` when the type layer is enabled.

Automatic classifications are recalculated during sync. Existing registered files may be copied to a new classification path, retaining the originals. Conflicts stop processing. Paths explicitly marked as manually classified within the same material root are retained.

## Local files

```text
Application folder/
  Unitflow.exe           Start here
  _internal/             Included runtime and dependencies; keep together
  USER_GUIDE.md
  TESTING.en.md
  CHANGELOG.en.md
  Course Materials/      Default for a fresh installation; configurable
  .unitflow/edimension/   Private settings, school session, manifest and scan records
```

Starting from a shortcut or another working folder still uses the application folder. A fresh installation defaults to `Course Materials`. If `Course Materials` does not exist but a sibling `课程资料` folder does, the Chinese folder is reused as the default. If both exist, `Course Materials` takes priority. **A saved job keeps its exact saved download path**; upgrading does not rename or move it. Change that path in **Download settings** when needed.

`.unitflow` may contain sensitive authentication data. Keep it private. Course materials and private state are not part of the software distribution.

## Updating and sharing

Exit Unitflow and the Edge windows it opened, then back up `.unitflow` and your materials to a location you control. Extract the new original ZIP into a separate temporary folder. Update the existing application folder with the new `Unitflow.exe`, the **complete matching** `_internal` folder and bundled documentation, preserving the existing `.unitflow` and material directories. Replace the runtime as a complete set; do not mix versions or merge a few dependency files. Automatic updates are not provided.

Keeping the same application root and `.unitflow` preserves the saved selection and Unitflow browser profile. Existing jobs continue using their stored paths, including `课程资料` or a custom location. The school may still require fresh authentication. If upgrading from the 0.3.0 source starter, keep the same root and private state, add the new runtime files and use `Unitflow.exe` instead of the old setup scripts.

To share the tool, send the original release ZIP. Do not zip your used application folder: it may contain course materials, course selections and login state.

## Periodic scans, login and file protection

Periodic scanning runs only after you select menu **4**, while the window and computer remain running. The screen can be off. `Ctrl+C`, Exit or closing the window stops the tool. No scans run while the computer sleeps, and missed rounds are not all replayed after waking. The tool creates no system scheduled task, startup entry or Codex follow-up and makes no model calls.

The school controls session expiry. Unitflow uses its own fixed, isolated Edge profile. Enter passwords and complete MFA yourself on the school page. Edge's native password manager is the intended way to save and fill a password; Unitflow does not store a separate password configuration. **The save prompt, persistence after exit and later autofill have not been verified in a live school test.** Keeping the same application folder and `.unitflow` avoids creating a fresh profile each time; it does not guarantee permanent login.

Local edits are not silently overwritten. On a conflict, local content and a remote copy are retained. Periodic scanning stops when login, a conflict or another failure needs attention. Completed downloads remain available; another sync checks each file again. Byte-range download resumption is not supported. Do not run two instances against the same state or output directories.

This is an internal team trial. The portable runtime removes environment setup; installed Edge, school connectivity and your authentication remain necessary. The earlier live-school test covered one course and three sample downloads. This English release does not establish a new full-course or school-wide live download result. Developer commands and integration details are in the [repository module guide](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.2/services/backend/README.md).
