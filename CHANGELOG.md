# Changelog

## Repository maintenance — 2026-10-21

- Keep one current README, changelog and backend integration guide; move user/testing guides into `docs/downloader` and collaboration material into `docs/team`.
- Replace the source launcher with `dev.cmd`, remove duplicate legacy wrappers and retire superseded draft/verification files from the working tree. Earlier versions remain in Git history and release tags.
- Preserve the current downloader SDK and the published 0.3.2 release. Packaging maps canonical documents to the existing flat portable document names; source layout cleanup is not a new application release.

## 0.3.2 — 2026-10-19

- Add the English Windows portable edition: `Unitflow-course-sync-0.3.2-windows-portable.zip`. Extract the entire folder and open `Unitflow.exe`; no Python or dependency setup is needed.
- Translate Unitflow's menus, prompts, progress, help and public error messages into English. Preserve original course names, attachment names and school content.
- Include English user and test guides. Fresh installations default to `Course Materials`; an existing sibling `课程资料` is reused as the default only when `Course Materials` does not exist. If both exist, `Course Materials` takes priority. Saved jobs retain their exact stored output paths, with no automatic rename or move.
- Retain saved course selection, incremental downloads, 1–5 simultaneous attachments (default 4), classification, private history, explicit foreground periodic scans and the reusable backend API.

The installed Edge browser, school network access and your own authentication are still required. No new live-school full-download, permanent-login or password-autofill claim is made. Follow the [test guide](docs/downloader/TESTING.md), and see [Releases](https://github.com/Unitflow-SUTD/sutd-study-assistant/releases/tag/course-sync-v0.3.2) for the release assets and recorded verification scope.

## 0.3.1 — 2026-10-19

- Introduce the Windows x64 portable ZIP with `Unitflow.exe`, included Python 3.12, Playwright/Node and pinned download dependencies. The menu in this release was Chinese.
- Keep runtime files in `_internal`, with private `.unitflow` and downloaded materials beside the application. Preserve user data during updates and replace the matching runtime as a complete set.
- Retain the reusable Python module and source-development entry. The full graphical interface and automatic updates remain future work.

The 0.3.1 preparation passed 171 source tests and controlled checks of the frozen EXE, bundled driver and a fresh Edge `about:blank` profile. These are historical checks of that version, not a second clean Windows machine or a live-school full download. See its [portable verification record](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.1/docs/technical/verification/2026-10-19-edimension-v0.3.1-portable.md).

## 0.3.0 — 2026-10-19

First team GitHub prerelease. The source starter required external Python.

- Consolidate course selection, sync, settings and history under one launcher.
- Default to application-local material and private-state directories; support 1–5 downloads (default 4) and optional type folders.
- Preserve course selection when changing settings. Import older Unitflow records only after an explicit choice, retaining the source.
- Recalculate automatic classification while preserving originals and local edits; retain conflict copies and cancellation.

The release passed 150 offline tests and starter-installation checks. See the historical [team-release record](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.0/docs/technical/verification/2026-10-19-team-trial-release.md).

## 0.2.0 — 2026-10-18

- Package course scanning and downloading as a reusable Python module and CLI, saving explicit course and output selection.
- Add one-shot and explicitly started foreground periodic scans, incremental checking, download verification, local-edit protection and private run summaries.
- Provide a wheel and Windows starter ZIP. The release passed 85 offline tests; its live-school record covered one course and three sample downloads.

Dates use Singapore time. Each historical record describes the version and scope actually checked; it does not imply a fresh school test for every later release.
