# Unitflow course downloader: maintenance and integration

Version **0.3.2** provides the reusable eDimension downloader and its English console interface. It discovers attachments in explicitly selected courses, downloads and classifies files, protects local edits, and records private scan summaries. The portable release bundles its runtime; the same Python package is the integration boundary for the future desktop application.

For daily use see the [user guide](../../docs/downloader/USER_GUIDE.md); for trial reporting see [testing](../../docs/downloader/TESTING.md). Electron, FastAPI, RAG, Outlook, automatic updates and a conflict-resolution UI are outside this module. A downloaded file has not necessarily been parsed for learning or question answering.

## Runtime and source development

The Windows x64 portable ZIP contains `Unitflow.exe`, matching `_internal/` materials, redistribution notices and user documentation. Users need installed Microsoft Edge, school access and their own authentication; they do not install Python, Node or dependencies. Keep the EXE and its complete matching runtime together.

Source development uses Windows x64 CPython 3.12 and Edge. From the repository root:

```powershell
.\dev.cmd --help
# If Python cannot be discovered, specify the real interpreter explicitly:
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\setup-course-sync.ps1 -PythonPath "C:\Path\To\Python312\python.exe"
```

`dev.cmd` delegates to `tools/start-course-sync.ps1`; missing or mismatched environments use the setup script. Setup prepares `services/backend/.venv` and fixed dependencies using official PyPI binary packages with SHA-256 checks; it does not open school pages. Runtime, source-build and portable-build locks remain separate. A missing lock or unsupported interpreter stops setup instead of relaxing requirements. Cache and temporary files stay in repository `.local/`; no developer-specific interpreter path is committed.

## Components and storage

| Component | Responsibility |
|---|---|
| `Settings` | Paths, school origin, timeouts, concurrency and explicit classification rules |
| `SessionManager` | Unitflow-owned browser profile, session checks, interactive authentication and profile locking |
| School API adapter | Course listing, content traversal and attachment discovery |
| Planner and classifier | Explainable destination and category decisions |
| Downloader and Manifest | Temporary downloads, integrity checks, source identities, hashes and local-edit baselines |
| `SyncClient` | Shared orchestration, progress, cancellation and structured results |
| `SyncJob` / `ScanRunner` | Saved course scope, fresh scans, foreground watch and redacted summaries |
| CLI / portable entry | User choices, commands and frozen-runtime diagnostics |

The application root determines defaults, independently of the current working directory:

| Data | Default location |
|---|---|
| Course files | `APPLICATION_ROOT/Course Materials/` |
| Private settings, profile, snapshot, Manifest and scan log | `APPLICATION_ROOT/.unitflow/edimension/` |
| Portable runtime | `APPLICATION_ROOT/_internal/` |

The frozen root is the EXE directory; the source launcher sets absolute `UNITFLOW_HOME`. Library callers should pass a writable `Settings(application_dir=...)` explicitly. Constructing settings creates no directories and reads no authentication state. Output and private state must be separate, non-nested directory trees.

Fresh defaults reuse sibling `课程资料` only when `Course Materials` is absent. Saved jobs retain their exact output path; upgrades do not rename or move files. Close Unitflow and its browser before replacing the paired EXE/runtime in the same application root, retaining private state and course files. Distribute only pristine release assets, never a used application directory.

## Shared Python API

Use synchronous APIs entirely inside one worker thread. Do not share Playwright objects across threads. Another thread may call `client.cancel()` to request cancellation; the owning worker closes its context. The CLI also cancels on `Ctrl+C`.

```python
from pathlib import Path
from unitflow.adapters.edimension import Settings, SyncClient, SyncError

settings = Settings(application_dir=Path("D:/Unitflow"), interactive=False)
try:
    with SyncClient(settings, on_progress=lambda event: print(event.phase)) as client:
        courses = client.list_courses()
        selected_ids = ("COURSE_ID",)  # Replace with the user's explicit selection.
        plan = client.plan(selected_ids)
        report = client.sync(selected_ids)
        print(report.status, report.summary)
except SyncError as error:
    print(error.status.state.value, error.status.code)
```

`list_courses()` returns a tuple of `Course`; `plan()` returns a tuple of `DownloadItem`; `sync()` returns `SyncReport`. Plans can contain incomplete discovery: inspect `client.discovery_errors`, `report.discovery_errors` and `report.connection_status`. Count actual `ItemResult` statuses through `report.summary`; discovered links are not completed downloads. Course IDs above are placeholders, never an instruction to select all courses. `interactive=False` exits when school authentication is needed.

For a saved scope, use the same entry as the menu and future desktop worker:

```python
from unitflow.adapters.edimension import ScanRunner, SyncJob

job = SyncJob.load(settings.data_dir / "sync-job.json")
result = ScanRunner(settings, job).run_once(interactive=False)
print(result.report.status, result.record)
```

The runnable example is [examples/course_sync.py](examples/course_sync.py). Future functions should share one backend runtime. The current Manifest is a download ledger, not a replacement for the planned SQLite task, event, checkpoint or SSE contracts.

## Saved jobs, scans and history

`SyncJob` schema 2 stores explicit course IDs, absolute output path, interval, concurrency and the type-folder option; schema 1 remains readable. Writes are atomic. Loading rejects empty scopes, duplicate JSON fields, unknown fields and relative output paths. Invalid configuration stops rather than selecting every course. Default concurrency is **4**, accepted range **1–5**; intervals accept **1–1440 minutes**. Changing download settings does not require course discovery or start a watch.

`ScanRunner.run_once()` returns `ScanResult(report, record)`. Each round owns and closes a fresh `SyncClient`, so it rediscovers attachments. `watch(stop_event)` waits only after complete success and stops on partial failure, conflicts, authentication errors, cancellation or logging failure. Waiting is cancellable; wake from sleep does not replay missed intervals. A runner lock and separate session lock prevent competing use. Do not run multiple instances against the same session/output directory.

Before school requests, the runner appends `RUN_STARTED`; completion appends `RUN_FINISHED` to private `scan-runs.jsonl`. Allowlisted summaries contain run ID, UTC times, course count, actual result counts, states and fixed error codes. They exclude course IDs/names, filenames, URLs, credentials and arbitrary exception text. History tolerates malformed lines. A missing finish record means interrupted or still running; failed logging stops later rounds without repeating downloads to repair history.

Watch is explicitly started in the foreground and stops with its window or cancellation. The module installs no scheduled task, service, startup entry or model-powered follow-up. Scanning and classification do not call a language model. The session-duration experiment remains paused and is not routine verification.

## Connection states and authentication

| Connection state | Meaning and caller action |
|---|---|
| `VALID` | School API confirmed the session; continue the selected task |
| `NEEDS_LOGIN` | Ask the user to complete normal school login/MFA |
| `NETWORK_ERROR` | Network, timeout or school outage; retry later without prompting for a password |
| `PERMISSION_DENIED` | Check selected-course access; do not loop through login |
| `UNKNOWN` | Unexpected response or local condition; inspect the redacted code |

These source states differ from task/report status. Enter `WAITING_AUTH` only when authentication is actually required; a network failure is not a login request. Batch reauthentication refreshes request contexts while retaining completed items.

Unitflow reuses its own fixed persistent Edge profile and authentication snapshot. It never reads or mirrors the user's daily Edge Cookie/password database or the reference prototype's runtime state. Password and MFA entry stay on school pages; Unitflow stores no separate password configuration. Edge-native password save/reopen/autofill is intended but still unverified. Session lifetime follows school policy; permanent login and automatic MFA are not promised. `--non-interactive` permits existing-session reuse only.

## Classification and file protection

Default layout is `Course / Week-or-original-area / File`, with an optional type layer. Clear source folders, titles, descriptions and filename rules determine weeks; uncertain items keep an available original area or use `_Unsorted`. Types are Notes, Slides, Assignments, Exams, Readings, Videos and fallback Others. No arbitrary layout templates or manual-classification editor are supplied.

Automatic classification is recalculated. Moving a Manifest-registered file into a new classification copies it while retaining the original and old SHA baseline; conflicts stop the scan. Only explicit `classification_source=manual` paths inside the same material root retain their manual location. User-moved files are not automatically relinked.

Attachment identity is separate from filename, including same-named files from distinct sources. Downloads use temporary files, validate content/integrity and then register completion; login pages and unsolicited `206`/`Content-Range` responses are rejected. Windows names and lengths are bounded. Locally edited files are retained with separate remote conflict copies; normal remote replacements also retain the previous version. Completed registered files survive cancellation and reconnects; retries resume per file, not at HTTP byte offsets.

`migrate` runs only after explicit user choice, defaulting to the user's old `%LOCALAPPDATA%/Unitflow/edimension`. It copies only Manifest-registered course files plus the old Unitflow configuration/profile/snapshot, preserving the source. Targets must be empty; inspect copied/missing counts before syncing. Constructing settings or changing a default path never triggers migration. Daily Edge state and reference-tool data are excluded.

## Maintenance, build and diagnostics

Developer commands include `login`, `courses`, `preview`, `sync`, `configure`, `run`, `watch`, `history` and `migrate`; use `dev.cmd COMMAND --help`. `preview`/`sync` require explicit course IDs; `configure` persists selection, while temporary `run` options do not rewrite it. `--output` and `--data-dir` provide explicit path overrides. User examples live in the [user guide](../../docs/downloader/USER_GUIDE.md).

From the repository root, with the appropriate locked environments already prepared:

```powershell
# Offline wheel/developer starter build; never overwrite published release assets.
.\services\backend\.venv\Scripts\python.exe -X utf8 tools/package-course-sync.py --output .local/repository-cleanup-check/source
# Dedicated Windows x64 CPython 3.12 env with runtime + portable-build locks.
.\.local\portable-build-env\Scripts\python.exe -X utf8 tools/package-course-sync-portable.py --output .local/repository-cleanup-check/portable
# Source regression tests (offline; no school access).
$env:PYTHONPATH = 'services/backend'
.\services\backend\.venv\Scripts\python.exe -X utf8 -m unittest discover -s services/backend/tests
```

`tools/package-course-sync.py` emits the SDK wheel, developer starter ZIP and checksums. The portable builder additionally emits the frozen ZIP and runtime manifest, using explicit source/dependency/document inputs. It excludes `.unitflow`, materials, `.local`, virtual environments and other private runtime data, including stray `.py` files in runtime folders. Portable users receive no installer scripts or SDK wheel. Keep published 0.3.2 assets immutable; repository maintenance is not a new product version.

Advanced `Unitflow.exe --diagnose` checks local runtime, paths and Edge discovery; `--diagnose-driver` additionally starts the bundled driver; `--diagnose-browser` uses a new temporary profile for Edge `about:blank`. These do not access school, daily Edge data or real Unitflow login state. Browser diagnostics are not part of normal startup. Diagnostic output includes the local application path and must be redacted before sharing.

The [0.3.2 evidence](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.2/docs/technical/verification/2026-10-19-edimension-v0.3.2-english.md) records 176 source tests and controlled frozen-runtime/driver/fresh-Edge checks. The [live record](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.2/docs/technical/verification/2026-10-18-edimension-live.md) covers one course, 34 discovered attachments and 3 sample downloads. Subsequent session failure does not establish an exact lifetime; see the [session protocol](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.2/docs/technical/verification/2026-10-18-session-duration-protocol.md). No second clean Windows machine, new school-wide full download or native password autofill is claimed.

## Provenance and boundaries

The implementation references source logic from local `D:/SUTD/edimension-sync`; no prototype credentials, configuration, snapshots, Cookie data, runtime databases, course files or virtual environments were imported. An explicit prototype license was not identified; confirm source rights and school usage boundaries before external distribution. Personal runtime data must never enter Git or software packages; share fixed codes and redacted summaries for diagnosis.

Design rationale is in [ADR 0004](https://github.com/Unitflow-SUTD/sutd-study-assistant/blob/course-sync-v0.3.2/docs/decisions/0004-portable-course-sync-runtime.md). Official references: [Playwright Edge support](https://playwright.dev/python/docs/browsers#google-chrome--microsoft-edge), [authentication-state protection](https://playwright.dev/python/docs/auth), [PyPA packaging](https://packaging.python.org/en/latest/tutorials/packaging-projects/) and [pip local installs](https://pip.pypa.io/en/stable/topics/local-project-installs/). Documentation describes component capabilities; actual SUTD evidence remains separately scoped.
