"""Chinese command-line entry point; parsing arguments does not launch a browser."""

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
    "login": "检查学校连接",
    "auth": "检查学校连接",
    "discover": "查找课程资料",
    "discovery": "查找课程资料",
    "plan": "整理下载计划",
    "download": "下载资料",
    "sync": "同步资料",
    "complete": "处理完成",
    "session": "学校连接",
    "waiting_auth": "等待学校认证",
    "discovering": "查找课程资料",
    "planned": "下载计划",
    "downloading": "下载资料",
    "storage": "保存同步记录",
    "retry_wait": "等待学校限流解除",
    "succeeded": "同步完成",
    "partial": "部分完成",
    "failed": "同步失败",
    "cancelled": "已取消",
}
_RESULTS = {
    "downloaded": "新增下载",
    "updated": "已更新",
    "unchanged": "未变化",
    "baseline-established": "已核对现有文件",
    "conflict": "本地修改冲突",
    "skipped": "跳过",
    "failed": "失败",
    "cancelled": "已取消",
    "auth-required": "等待重新登录",
    "unexpected-content": "返回内容异常",
}


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--output", type=Path, default=argparse.SUPPRESS, help="课程文件保存目录")
    common.add_argument("--data-dir", type=Path, default=argparse.SUPPRESS, help="Unitflow 专属会话与状态目录")
    common.add_argument("--concurrency", type=int, choices=range(1, 6), default=argparse.SUPPRESS,
                        help="同时下载数，默认4，上限5")
    common.add_argument("--type-directories", action=argparse.BooleanOptionalAction,
                        default=argparse.SUPPRESS, help="启用类型子目录；默认只按课程/周或区域分类")
    common.add_argument(
        "--non-interactive", action="store_true", default=argparse.SUPPRESS,
        help="只复用已有登录；需要学校认证时退出，不弹登录页面",
    )
    parser = argparse.ArgumentParser(
        prog="unitflow-course-sync", parents=[common],
        description="eDimension 课程下载与分类。无命令时进入中文向导，不会默认下载全部课程。",
    )
    commands = parser.add_subparsers(dest="command", metavar="命令")
    commands.add_parser("login", parents=[common], help="检查登录，需要时由你完成学校正常认证")
    commands.add_parser("courses", parents=[common], help="列出可访问课程与课程 ID")
    for name, help_text in (("preview", "只查看指定课程的下载计划"), ("sync", "下载并分类指定课程")):
        command = commands.add_parser(name, parents=[common], help=help_text)
        command.add_argument("--course-id", action="append", required=True, help="完整课程 ID；多门课重复填写")
    configure = commands.add_parser("configure", parents=[common], help="保存需要扫描的课程和资料目录")
    configure.add_argument("--course-id", action="append", help="指定课程 ID；省略时进入选课向导")
    configure.add_argument("--interval-minutes", type=int, default=60, help="显式启用定期扫描后的间隔，默认60分钟")
    commands.add_parser("run", parents=[common], help="按保存的选择扫描并增量下载一次")
    watch = commands.add_parser("watch", parents=[common], help="在当前窗口定期扫描；需要登录或出错时停止")
    watch.add_argument("--interval-minutes", type=int, help="本次定期扫描间隔；不修改已保存设置")
    history = commands.add_parser("history", parents=[common], help="查看本地扫描摘要，不访问学校")
    history.add_argument("--limit", type=int, default=10, help="显示最近多少轮，范围1至100")
    migrate = commands.add_parser("migrate", parents=[common], help="显式导入旧 Unitflow 的选择、记录和已登记文件，保留原件")
    migrate.add_argument("--from-data-dir", type=Path, default=None, help="旧 Unitflow 状态目录；默认旧本机应用数据目录")
    return parser


def _progress(progress: Progress) -> None:
    phase = _PHASES.get(progress.phase.lower(), progress.phase)
    count = f" {progress.completed}"
    if progress.total is not None:
        count += f"/{progress.total}"
    elif not progress.completed:
        count = ""
    display_message = progress.message
    prefix, separator, tail = display_message.partition("：")
    if prefix in _RESULTS:
        display_message = _RESULTS[prefix] + separator + tail
    message = f"：{display_message}" if display_message else ""
    print(f"[{phase}{count}]{message}", flush=True)


def _show_courses(courses: tuple[Course, ...]) -> None:
    for number, course in enumerate(courses, 1):
        print(f"  {number}. {course.name}  [ID: {course.id}]")
    if not courses:
        print("当前没有可访问的课程；本次不会下载任何资料。")


def _show_plan(items: tuple[DownloadItem, ...], discovery_errors: tuple[dict, ...]) -> None:
    print(f"\n发现 {len(items)} 个待核对的附件；这不是成功下载数量。")
    for number, item in enumerate(items, 1):
        print(f"  {number}. {item.attachment.course_name} / {item.week} / {item.item_type}")
        print(f"     {item.destination}")
    if discovery_errors:
        fatal = sum(bool(error.get("fatal", True)) for error in discovery_errors)
        if fatal:
            print(f"有 {fatal} 个位置未能完成发现；这份计划可能不完整。")
        else:
            print("部分分类参考信息不可用，将根据目录、标题和文件名分类。")
        _show_discovery_errors(discovery_errors)
    if not items:
        print("没有可处理的附件。")


def _show_discovery_errors(errors: tuple[dict, ...]) -> None:
    for error in errors:
        # Only the connector's fixed public message/code are displayed, never raw details.
        code = error.get("code", "SOURCE_ERROR")
        message = error.get("message", "该位置未能完成处理，请稍后重试。")
        print(f"  {message} [{code}]")


def _show_report(report: SyncReport) -> None:
    labels = {
        "SUCCEEDED": "同步完成", "PARTIAL": "部分完成", "FAILED": "同步失败",
        "CANCELLED": "已取消", "WAITING_AUTH": "等待重新登录", "INTERRUPTED": "同步中断",
    }
    print(f"\n{labels.get(report.status.upper(), report.status)}")
    for status, count in report.summary.items():
        print(f"  {_RESULTS.get(status.lower(), status)}：{count}")
    if report.discovery_errors:
        print(f"  需要留意的处理提示：{len(report.discovery_errors)}")
        _show_discovery_errors(report.discovery_errors)
    for result in report.items:
        if result.status.lower() in {"failed", "conflict", "auth-required", "unexpected-content"}:
            print(f"  需处理：{result.item.destination.name}（{_RESULTS.get(result.status.lower(), result.status)}）")
            message = result.details.get("error") or result.details.get("reason")
            if message:
                print(f"    {message}")
    print("已完成文件会保留；再次同步将按文件核对，不是字节断点续传。")


def _select_courses(courses: tuple[Course, ...]) -> tuple[str, ...]:
    while True:
        selection = input("输入要处理的课程序号（可用空格或逗号分隔，直接回车退出）：").strip()
        if not selection:
            return ()
        try:
            numbers = [int(value) for value in selection.replace("，", ",").replace(",", " ").split()]
            if not numbers or any(number < 1 or number > len(courses) for number in numbers):
                raise ValueError
        except ValueError:
            print("请输入上方列出的有效序号，例如 1 3。")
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
        print(f"资料目录：{settings.output_dir}")
        output = input("回车使用此目录，或输入其他资料目录：").strip().strip('"')
        if output:
            settings = replace(settings, output_dir=Path(output))
        print("仅保存你选择的课程。需要认证时，请在学校正常页面完成。")
        with SyncClient(settings, on_progress=_progress) as client:
            courses = client.list_courses()
            _show_courses(courses)
            course_ids = _select_courses(courses) if courses else ()
        if not course_ids:
            return None
    job = SyncJob(tuple(course_ids), settings.output_dir, interval_minutes,
                  settings.download_concurrency, settings.include_type_directory)
    job.save(settings.data_dir / "sync-job.json")
    print(f"已保存 {len(job.course_ids)} 门课程的选择。资料目录：{job.output_dir}")
    print("设置已保存；尚未启动定期扫描。")
    return job


def _result_exit(result):
    _show_report(result.report)
    if result.record.get("localLogStatus") == "FAILED":
        print("本地扫描记录未能保存，请检查目录权限和磁盘空间。")
    if result.report.status == "CANCELLED":
        return 130
    return 0 if result.report.status == "SUCCEEDED" else 1


def _run_job(settings, job, *, watch=False):
    from .jobs import ScanRunner

    runner = ScanRunner(settings, job, on_progress=_progress)
    if not watch:
        return _result_exit(runner.run_once(interactive=settings.interactive))
    print(f"已启动当前窗口的定期扫描，间隔 {job.interval_minutes} 分钟。按 Ctrl+C 或关闭窗口停止。")
    print("学校要求认证或本轮未完整成功时会停止；请完成认证或处理问题后重新启动。")
    stop = threading.Event()
    code = 0
    runs = runner.watch(stop)
    try:
        for result in runs:
            code = _result_exit(result)
            if code:
                break
            print(f"本轮结束，等待 {job.interval_minutes} 分钟。")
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
        print("尚无扫描记录。")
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
    labels = {"SUCCEEDED": "同步完成", "PARTIAL": "部分完成", "FAILED": "同步失败", "CANCELLED": "已取消"}
    for row in reversed(tuple(rows.values())):
        at = row.get("completedAt") or row.get("startedAt")
        try:
            at = datetime.fromisoformat(at).astimezone().strftime("%Y-%m-%d %H:%M:%S")
        except (TypeError, ValueError):
            at = "时间未知"
        status = row.get("status")
        label = labels.get(status, "结果未确认") if isinstance(status, str) else "结果未确认"
        if row["event"] == "RUN_STARTED":
            label = "运行中或意外中断"
        print(f"{at}  {label}")
        connection = row.get("connectionState")
        actions = {"NEEDS_LOGIN": "需要学校登录，请先运行一次普通同步完成认证。",
                   "NETWORK_ERROR": "网络或学校服务暂时不可用。", "PERMISSION_DENIED": "请检查课程访问权限。"}
        if isinstance(connection, str) and connection in actions:
            print(f"  {actions[connection]}")
        if row.get("code") == "LOCAL_LOG_FAILED":
            print("  本地记录保存失败，请检查磁盘空间和目录权限。")
        summary = row.get("summary")
        if isinstance(summary, dict):
            for key, name in _RESULTS.items():
                count = summary.get(key)
                if type(count) is int and count >= 0:
                    print(f"  {name}：{count}")
    return 0


def _menu(settings):
    from .jobs import SyncJob

    if not settings.interactive:
        print("非交互模式请指定 run、sync 或其他明确命令。", file=sys.stderr)
        return 2
    path = settings.data_dir / "sync-job.json"
    if not path.exists():
        previous = legacy_data_dir()
        if previous.resolve() != settings.data_dir and any((previous / name).is_file() for name in ("sync-job.json", "manifest.json")):
            print("检测到旧 Unitflow 记录，可导入已选课程、已登记资料和专属登录状态；原文件保留。")
            choice = input("1 导入旧记录 / 2 重新配置（回车） / 0 退出：").strip()
            if choice == "0":
                return 0
            if choice == "1":
                _migrate(settings, previous)
                return 0
        job = _configure(settings)
        if job is None:
            return 0
        choice = input("输入 d 立即扫描下载；直接回车仅保存选择：").strip().lower()
        return _run_job(settings, job) if choice == "d" else 0
    job = SyncJob.load(path)
    print(f"已保存 {len(job.course_ids)} 门课程；资料目录：{job.output_dir}；同时下载 {job.download_concurrency} 个")
    choice = input("1 立即同步（回车） / 2 更改课程 / 3 查看记录 / 4 定期扫描 / 5 下载设置 / 0 退出：").strip()
    if choice == "2":
        _configure(replace(settings, output_dir=job.output_dir, download_concurrency=job.download_concurrency,
                           include_type_directory=job.include_type_directory), interval_minutes=job.interval_minutes)
        return 0
    if choice == "5":
        output = input(f"资料目录（回车保留 {job.output_dir}）：").strip().strip('"')
        concurrency = input(f"同时下载数 1～5（回车保留 {job.download_concurrency}）：").strip()
        layout = input(f"类型子目录 y/n（回车保留 {'开启' if job.include_type_directory else '关闭'}）：").strip().lower()
        if layout not in {"", "y", "n"}:
            raise ValueError("类型子目录请输入 y 或 n。")
        changed = replace(job, output_dir=Path(output) if output else job.output_dir,
                          download_concurrency=int(concurrency) if concurrency else job.download_concurrency,
                          include_type_directory=(layout == "y") if layout else job.include_type_directory)
        # Validate private and material trees before persisting settings.
        replace(settings, output_dir=changed.output_dir)
        changed.save(path)
        print("下载设置已保存，课程选择保留。")
        return 0
    if choice == "3":
        return _history(settings)
    if choice in ("", "1", "4"):
        return _run_job(settings, job, watch=choice == "4")
    return 0


def _migrate(settings, source):
    from .migration import import_legacy

    result = import_legacy(settings, source)
    print(f"旧记录导入完成；复制资料 {result['files_copied']} 个，缺失文件 {result['missing_files']} 个。")
    print("原目录和原文件均保留。请重新打开启动入口，检查设置后再同步。")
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
            print("Unitflow · 课程扫描与下载")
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
                print("尚未保存课程选择，请先运行启动.cmd 的选课向导。", file=sys.stderr)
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
                print("\n已请求停止。已完成文件会保留，未完成文件不会作为完成资料登记。")
                return 130
    except SyncError as error:
        print(f"\n{error.status.message} [{error.status.code}]", file=sys.stderr)
        return 1
    except (ValueError, OSError):
        print("\n配置或本地文件操作失败；请检查目录、权限和可用空间。资料目录与会话目录不能相同或互相包含。", file=sys.stderr)
        return 2
    except ModuleNotFoundError:
        print("\n运行环境尚未准备完整；请运行根目录的启动.cmd 自动准备。", file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        print("\n本次操作已停止。")
        return 130
    except Exception:
        # External exception strings may contain request URLs or authentication context.
        print("\n本次操作遇到未预期错误；已完成文件保留，请重试或联系团队检查。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
