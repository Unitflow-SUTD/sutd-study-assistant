"""English command-line entry point; parsing arguments does not launch a browser."""

from __future__ import annotations

import argparse
from collections import OrderedDict
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
import sys
import threading

from .models import ConnectionState, Course, DownloadItem, Progress, SyncError, SyncReport
from .settings import Settings, legacy_data_dir


_PHASES = {
    "login": "Checking school connection",
    "auth": "Checking school connection",
    "discover": "Finding course materials",
    "discovery": "Finding course materials",
    "plan": "Preparing download plan",
    "download": "Downloading materials",
    "sync": "Syncing materials",
    "complete": "Completed",
    "session": "School connection",
    "waiting_auth": "Waiting for school sign-in",
    "discovering": "Finding course materials",
    "planned": "Download plan",
    "downloading": "Downloading materials",
    "storage": "Saving sync records",
    "retry_wait": "Waiting for school rate limit",
    "succeeded": "Sync completed",
    "partial": "Partially completed",
    "failed": "Sync failed",
    "cancelled": "Cancelled",
}
_RESULTS = {
    "downloaded": "Downloaded",
    "updated": "Updated",
    "unchanged": "Unchanged",
    "baseline-established": "Existing file verified",
    "conflict": "Local changes conflict",
    "skipped": "Skipped",
    "failed": "Failed",
    "cancelled": "Cancelled",
    "auth-required": "Sign-in required",
    "unexpected-content": "Unexpected response content",
}


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--output", type=Path, default=argparse.SUPPRESS, help="directory for course materials")
    common.add_argument("--data-dir", type=Path, default=argparse.SUPPRESS, help="directory for Unitflow's isolated session and state")
    common.add_argument("--concurrency", type=int, choices=range(1, 6), default=argparse.SUPPRESS,
                        help="concurrent downloads (default: 4, maximum: 5)")
    common.add_argument("--type-directories", action=argparse.BooleanOptionalAction,
                        default=argparse.SUPPRESS, help="add type subfolders; default layout is course/week or area")
    common.add_argument(
        "--non-interactive", action="store_true", default=argparse.SUPPRESS,
        help="reuse saved sign-in only; exit without a login window if school sign-in is required",
    )
    parser = argparse.ArgumentParser(
        prog="Unitflow.exe" if getattr(sys, "frozen", False) else "unitflow-course-sync", parents=[common],
        description="Download and organise eDimension course materials. Run without a command for the guided menu; courses are never all selected by default.",
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    commands.add_parser("login", parents=[common], help="check sign-in and let you complete school authentication if needed")
    commands.add_parser("courses", parents=[common], help="list accessible courses and course IDs")
    for name, help_text in (("preview", "preview the download plan for selected courses"), ("sync", "download and organise selected courses")):
        command = commands.add_parser(name, parents=[common], help=help_text)
        command.add_argument("--course-id", action="append", required=True, help="full course ID; repeat for multiple courses")
    configure = commands.add_parser("configure", parents=[common], help="save selected courses and the materials directory")
    configure.add_argument("--course-id", action="append", help="course ID; omit to open the course selection guide")
    configure.add_argument("--interval-minutes", type=int, default=60, help="interval when periodic scanning is explicitly started (default: 60 minutes)")
    commands.add_parser("run", parents=[common], help="scan saved courses and download changes once")
    watch = commands.add_parser("watch", parents=[common], help="scan periodically in this window; stop if sign-in is needed or an error occurs")
    watch.add_argument("--interval-minutes", type=int, help="interval for this run; does not change saved settings")
    history = commands.add_parser("history", parents=[common], help="view local scan summaries without contacting the school")
    history.add_argument("--limit", type=int, default=10, help="number of recent runs to show (1 to 100)")
    migrate = commands.add_parser("migrate", parents=[common], help="explicitly import old Unitflow selections, records and registered files; keep originals")
    migrate.add_argument("--from-data-dir", type=Path, default=None, help="old Unitflow state directory; defaults to the previous local application data directory")
    return parser


def _progress(progress: Progress) -> None:
    phase = _PHASES.get(progress.phase.lower(), progress.phase)
    count = f" {progress.completed}"
    if progress.total is not None:
        count += f"/{progress.total}"
    elif not progress.completed:
        count = ""
    display_message = progress.message
    for separator in (":", "："):
        prefix, found, tail = display_message.partition(separator)
        if found and prefix in _RESULTS:
            display_message = f"{_RESULTS[prefix]}: {tail.lstrip()}"
            break
    message = f": {display_message}" if display_message else ""
    print(f"[{phase}{count}]{message}", flush=True)


def _show_courses(courses: tuple[Course, ...]) -> None:
    for number, course in enumerate(courses, 1):
        print(f"  {number}. {course.name}  [ID: {course.id}]")
    if not courses:
        print("No accessible courses were found. No materials will be downloaded.")


def _show_plan(items: tuple[DownloadItem, ...], discovery_errors: tuple[dict, ...]) -> None:
    print(f"\nFound {len(items)} attachments to check; this is not a successful download count.")
    for number, item in enumerate(items, 1):
        print(f"  {number}. {item.attachment.course_name} / {item.week} / {item.item_type}")
        print(f"     {item.destination}")
    if discovery_errors:
        fatal = sum(bool(error.get("fatal", True)) for error in discovery_errors)
        if fatal:
            print(f"Discovery failed at {fatal} locations; this plan may be incomplete.")
        else:
            print("Some classification references are unavailable. Folders, titles and file names will be used.")
        _show_discovery_errors(discovery_errors)
    if not items:
        print("No attachments are available to process.")


def _show_discovery_errors(errors: tuple[dict, ...]) -> None:
    for error in errors:
        # Only the connector's fixed public message/code are displayed, never raw details.
        code = error.get("code", "SOURCE_ERROR")
        message = error.get("message", "This location could not be processed. Please try again later.")
        print(f"  {message} [{code}]")


def _show_report(report: SyncReport) -> None:
    labels = {
        "SUCCEEDED": "Sync completed", "PARTIAL": "Partially completed", "FAILED": "Sync failed",
        "CANCELLED": "Cancelled", "WAITING_AUTH": "Sign-in required", "INTERRUPTED": "Sync interrupted",
    }
    print(f"\n{labels.get(report.status.upper(), report.status)}")
    for status, count in report.summary.items():
        print(f"  {_RESULTS.get(status.lower(), status)}: {count}")
    if report.discovery_errors:
        print(f"  Processing notices: {len(report.discovery_errors)}")
        _show_discovery_errors(report.discovery_errors)
    for result in report.items:
        if result.status.lower() in {"failed", "conflict", "auth-required", "unexpected-content"}:
            print(f"  Action needed: {result.item.destination.name} ({_RESULTS.get(result.status.lower(), result.status)})")
            message = result.details.get("error") or result.details.get("reason")
            if message:
                print(f"    {message}")
    print("Completed files are kept. The next sync checks each file; partial files are downloaded again.")


def _select_courses(courses: tuple[Course, ...]) -> tuple[str, ...]:
    while True:
        selection = input("Select course numbers (separate with spaces or commas; Enter to exit): ").strip()
        if not selection:
            return ()
        try:
            numbers = [int(value) for value in selection.replace("，", ",").replace(",", " ").split()]
            if not numbers or any(number < 1 or number > len(courses) for number in numbers):
                raise ValueError
        except ValueError:
            print("Enter valid course numbers from the list, for example: 1 3.")
            continue
        return tuple(dict.fromkeys(courses[number - 1].id for number in numbers))


def _configure(settings, course_ids=None, interval_minutes=60):
    from .jobs import SyncJob
    from .service import SyncClient

    if type(interval_minutes) is not int or not 1 <= interval_minutes <= 1440:
        raise ValueError("Invalid scan interval")
    if not course_ids:
        if not settings.interactive:
            raise ValueError("Course selection is required without a prompt")
        print(f"Materials directory: {settings.output_dir}")
        output = input("Press Enter to use this directory, or enter another materials directory: ").strip().strip('"')
        if output:
            settings = replace(settings, output_dir=Path(output))
        print("Only your selected courses will be saved. Complete any required sign-in on the school's normal page.")
        with SyncClient(settings, on_progress=_progress) as client:
            courses = client.list_courses()
            _show_courses(courses)
            course_ids = _select_courses(courses) if courses else ()
        if not course_ids:
            return None
    job = SyncJob(tuple(course_ids), settings.output_dir, interval_minutes,
                  settings.download_concurrency, settings.include_type_directory)
    job.save(settings.data_dir / "sync-job.json")
    print(f"Saved {len(job.course_ids)} selected courses. Materials directory: {job.output_dir}")
    print("Settings saved. Periodic scanning has not been started.")
    return job


def _result_exit(result):
    _show_report(result.report)
    if result.record.get("localLogStatus") == "FAILED":
        print("The local scan record could not be saved. Check directory permissions and disk space.")
    if result.report.status == "CANCELLED":
        return 130
    return 0 if result.report.status == "SUCCEEDED" else 1


def _run_job(settings, job, *, watch=False):
    from .jobs import ScanRunner

    runner = ScanRunner(settings, job, on_progress=_progress)
    if not watch:
        return _result_exit(runner.run_once(interactive=settings.interactive))
    print(f"Periodic scanning started in this window, every {job.interval_minutes} minutes. Press Ctrl+C or close the window to stop.")
    print("Scanning stops if school sign-in is required or a run is incomplete. Resolve the issue, then restart scanning.")
    stop = threading.Event()
    code = 0
    runs = runner.watch(stop)
    try:
        for result in runs:
            code = _result_exit(result)
            if code:
                break
            print(f"Run finished. Waiting {job.interval_minutes} minutes.")
    except KeyboardInterrupt:
        code = 130
    finally:
        stop.set()
        runs.close()
    return code


def _history(settings, limit=10):
    if isinstance(limit, bool) or not 1 <= limit <= 100:
        raise ValueError("Invalid history limit")
    path = settings.data_dir / "scan-runs.jsonl"
    if not path.exists():
        print("No scan history yet.")
        return 0
    rows = OrderedDict()
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict) or row.get("event") not in ("RUN_STARTED", "RUN_FINISHED"):
                continue
            run_id = row.get("runId")
            if not isinstance(run_id, str):
                continue
            rows[run_id] = row
            rows.move_to_end(run_id)
            if len(rows) > limit:
                rows.popitem(last=False)
    labels = {"SUCCEEDED": "Sync completed", "PARTIAL": "Partially completed", "FAILED": "Sync failed", "CANCELLED": "Cancelled"}
    for row in reversed(tuple(rows.values())):
        at = row.get("completedAt") or row.get("startedAt")
        try:
            at = datetime.fromisoformat(at).astimezone().strftime("%Y-%m-%d %H:%M:%S")
        except (TypeError, ValueError):
            at = "Unknown time"
        status = row.get("status")
        label = labels.get(status, "Result unconfirmed") if isinstance(status, str) else "Result unconfirmed"
        if row["event"] == "RUN_STARTED":
            label = "Running or unexpectedly interrupted"
        print(f"{at}  {label}")
        connection = row.get("connectionState")
        actions = {"NEEDS_LOGIN": "School sign-in is required. Start a normal sync to complete authentication.",
                   "NETWORK_ERROR": "The network or school service is temporarily unavailable.", "PERMISSION_DENIED": "Check your access to the course."}
        if isinstance(connection, str) and connection in actions:
            print(f"  {actions[connection]}")
        if row.get("code") == "LOCAL_LOG_FAILED":
            print("  The local record could not be saved. Check disk space and directory permissions.")
        summary = row.get("summary")
        if isinstance(summary, dict):
            for key, name in _RESULTS.items():
                count = summary.get(key)
                if type(count) is int and count >= 0:
                    print(f"  {name}: {count}")
    return 0


def _menu(settings):
    from .jobs import SyncJob

    if not settings.interactive:
        print("Non-interactive mode requires run, sync or another explicit command.", file=sys.stderr)
        return 2
    path = settings.data_dir / "sync-job.json"
    if not path.exists():
        previous = legacy_data_dir()
        if previous.resolve() != settings.data_dir and any((previous / name).is_file() for name in ("sync-job.json", "manifest.json")):
            print("Previous Unitflow records were found. You can import selected courses, registered materials and isolated sign-in state; originals are kept.")
            choice = input("1 Import old records / 2 Set up again (Enter) / 0 Exit: ").strip()
            if choice == "0":
                return 0
            if choice == "1":
                _migrate(settings, previous)
                return 0
        job = _configure(settings)
        if job is None:
            return 0
        choice = input("Enter d to scan and download now, or press Enter to save your selection only: ").strip().lower()
        return _run_job(settings, job) if choice == "d" else 0
    job = SyncJob.load(path)
    print(f"Saved courses: {len(job.course_ids)}; materials directory: {job.output_dir}; concurrent downloads: {job.download_concurrency}")
    choice = input("1 Sync now (Enter) / 2 Change courses / 3 View history / 4 Periodic scan / 5 Download settings / 0 Exit: ").strip()
    if choice == "2":
        _configure(replace(settings, output_dir=job.output_dir, download_concurrency=job.download_concurrency,
                           include_type_directory=job.include_type_directory), interval_minutes=job.interval_minutes)
        return 0
    if choice == "5":
        output = input(f"Materials directory (Enter to keep {job.output_dir}): ").strip().strip('"')
        concurrency = input(f"Concurrent downloads 1 to 5 (Enter to keep {job.download_concurrency}): ").strip()
        layout = input(f"Type subfolders y/n (Enter to keep {'on' if job.include_type_directory else 'off'}): ").strip().lower()
        if layout not in {"", "y", "n"}:
            raise ValueError("Enter y or n for type subfolders.")
        changed = replace(job, output_dir=Path(output) if output else job.output_dir,
                          download_concurrency=int(concurrency) if concurrency else job.download_concurrency,
                          include_type_directory=(layout == "y") if layout else job.include_type_directory)
        # Validate private and material trees before persisting settings.
        replace(settings, output_dir=changed.output_dir)
        changed.save(path)
        print("Download settings saved. Your course selection is unchanged.")
        return 0
    if choice == "3":
        return _history(settings)
    if choice in ("", "1", "4"):
        return _run_job(settings, job, watch=choice == "4")
    return 0


def _migrate(settings, source):
    from .migration import import_legacy

    result = import_legacy(settings, source)
    print(f"Old records imported: {result['files_copied']} files copied, {result['missing_files']} files missing.")
    print("The original directory and files are kept. Reopen Unitflow and review your settings before syncing.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        options = {}
        if hasattr(args, "output"):
            options["output_dir"] = args.output
        if hasattr(args, "data_dir"):
            options["data_dir"] = args.data_dir
        if hasattr(args, "concurrency"):
            options["download_concurrency"] = args.concurrency
        if hasattr(args, "type_directories"):
            options["include_type_directory"] = args.type_directories
        options["interactive"] = not getattr(args, "non_interactive", False)
        settings = Settings(**options)
        # Import after argument parsing so --help remains usable before dependencies are prepared.
        from .service import SyncClient
        from .jobs import SyncJob

        if args.command is None:
            print("Unitflow - Course Scan and Download")
            return _menu(settings)
        if args.command == "configure":
            _configure(settings, args.course_id, args.interval_minutes)
            return 0
        if args.command == "history":
            return _history(settings, args.limit)
        if args.command == "migrate":
            return _migrate(settings, args.from_data_dir or legacy_data_dir())
        if args.command in {"run", "watch"}:
            path = settings.data_dir / "sync-job.json"
            if not path.is_file():
                print("No course selection is saved. Open Unitflow without a command to select courses first.", file=sys.stderr)
                return 2
            job = SyncJob.load(path)
            if hasattr(args, "output"):
                job = replace(job, output_dir=settings.output_dir)
            if hasattr(args, "concurrency"):
                job = replace(job, download_concurrency=settings.download_concurrency)
            if hasattr(args, "type_directories"):
                job = replace(job, include_type_directory=settings.include_type_directory)
            if args.command == "watch" and args.interval_minutes is not None:
                job = replace(job, interval_minutes=args.interval_minutes)
            return _run_job(settings, job, watch=args.command == "watch")
        if args.command == "sync":
            return _run_job(settings, SyncJob(tuple(dict.fromkeys(args.course_id)), settings.output_dir,
                download_concurrency=settings.download_concurrency, include_type_directory=settings.include_type_directory))

        with SyncClient(settings, on_progress=_progress) as client:
            try:
                if args.command == "login":
                    status = client.login()
                    print(f"{status.message} [{status.code}]")
                    return 0 if status.state == ConnectionState.VALID else 1
                if args.command == "courses":
                    _show_courses(client.list_courses())
                    return 0
                course_ids = tuple(dict.fromkeys(args.course_id))
                if args.command == "preview":
                    _show_plan(client.plan(course_ids), client.discovery_errors)
                    return 1 if client.discovery_errors else 0
            except KeyboardInterrupt:
                client.cancel()
                print("\nStop requested. Completed files are kept; incomplete files are not marked as complete.")
                return 130
    except SyncError as error:
        print(f"\n{error.status.message} [{error.status.code}]", file=sys.stderr)
        return 1
    except (ValueError, OSError):
        print("\nA setting or local file operation failed. Check directories, permissions and disk space. Materials and session directories must be separate and cannot contain each other.", file=sys.stderr)
        return 2
    except ModuleNotFoundError:
        if getattr(sys, "frozen", False):
            message = "The runtime is incomplete. Extract the full portable package again and keep Unitflow.exe with its _internal folder."
        else:
            message = "The runtime is incomplete. Install the backend's locked dependencies in your development environment."
        print(f"\n{message}", file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        print("\nOperation stopped.")
        return 130
    except Exception:
        # External exception strings may contain request URLs or authentication context.
        print("\nAn unexpected error occurred. Completed files are kept. Please retry or ask the team to investigate.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
