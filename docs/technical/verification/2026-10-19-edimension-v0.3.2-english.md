# 0.3.2 English portable edition verification

Date: 2026-10-19, Singapore. The user requested an English version of the portable course downloader. This release retains the existing one-folder runtime and installed Edge requirement.

## Changes and compatibility

- Translate the console menu, all command help, progress labels, reports, prompts and fixed public errors into English. Original school course names, attachment names and classification inputs retain their language.
- Bundle `USER_GUIDE.md`, `TESTING.en.md` and `CHANGELOG.en.md`. Source development launchers remain available separately.
- Fresh installations default to `Course Materials` beside the EXE. If that path is absent and the previous sibling `课程资料` directory exists, reuse it. If both exist, prefer the English default. Saved jobs keep their exact stored output paths. No existing directory is renamed or moved.
- Preserve error codes, session recovery, authentication, download concurrency, classification, file protection and manifest formats. Independent review found only public-text changes in the business modules; Chinese content matching and punctuation input remain supported.
- Extend source/runtime packaging guards to reject the English material directory as private data, including Windows case variants.

## Source checks

```powershell
$env:PYTHONPATH = 'services/backend'
.\services\backend\.venv\Scripts\python.exe -X utf8 -m unittest discover -s services/backend/tests
```

**176 tests passed in 13.040 seconds, with no skips.** Targeted checks cover English menu/help, Unicode filenames, Chinese-comma course selection, default-path compatibility and English bundle documents. New expectations failed before implementation and passed afterward. Independent code review approved the changes; authentication and download control flow were preserved.

## Actual frozen executable

The final ZIP was extracted into a new Chinese/space path outside the source tree. Child processes received only Windows System32 on PATH, invalid external PYTHONHOME/PYTHONPATH, and an incorrect inherited UNITFLOW_HOME. Using the actual `Unitflow.exe`:

1. Root help and all nine subcommand help pages succeeded in English without school access.
2. Local diagnostics reported version 0.3.2, frozen CPython 3.12.14, the correct writable application root and installed Edge.
3. The bundled Node/Playwright driver started successfully without an external Node path.
4. A fresh temporary, empty Edge profile with sandbox opened only `about:blank`, then closed and cleaned up. Existing browser profiles were not used.
5. Diagnostics created no private state or material directories. An explicit fictional course selection then saved concurrency 5 and the fresh `Course Materials` path. English history and saved-menu exit succeeded.
6. All 283 runtime file hashes, 40 source/build input hashes, 10 license files and 5 bundled relative document links were verified. No external Python/Node installation, pip setup, browser download, real school data or course sync was used.

These checks took about 5.61 seconds in the child-process-permitted execution environment. Private evidence is `.local/portable-verification/english-0.3.2.json`; the used verification directory is not distributed.

## Final artifacts

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `Unitflow-course-sync-0.3.2-windows-portable.zip` | 49,918,336 | `7a9e9af259970c330bfadeff8455d2cd40b821ef4a904cf12bca5d1f48429888` |
| `unitflow_backend-0.3.2-py3-none-any.whl` | 52,661 | `7c39f61da688bfcc4b3b969941d2de5ee41b5d9cf2c44ea1e8a1ef6f38f35c08` |

The ZIP contains 286 file members. Runtime materials total 136,898,675 bytes, excluding later user state and downloaded courses. `runtime-manifest.json` records language `en`, runtime/dependency versions and file hashes. `release-manifest.json` binds the verified assets to the final source commit and fixed `course-sync-v0.3.2` tag. Earlier releases remain unchanged.

## Limits

This was a controlled test on the current development computer. A separate clean Windows machine, real school full-course downloads, saved-password/reopen/autofill behavior and real download speedup remain untested in this release. School requests were **0**. No scheduled task or model follow-up was enabled; the manual session experiment remains paused.

See the [English user guide](../../downloader/USER_GUIDE.md), [test guide](../../downloader/TESTING.md) and existing [portable runtime decision](../../decisions/0004-portable-course-sync-runtime.md). This is a language and compatibility update; no new packaging architecture or dependencies were introduced. Repository paths were consolidated on 2026-10-21; the artifact names and hashes recorded above remain those of the unchanged published 0.3.2 release.
