"""Chinese command-line entry point; parsing arguments does not launch a browser."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
import sys

from .models import ConnectionState, Course, DownloadItem, Progress, SyncError, SyncReport
from .settings import Settings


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


def _wizard(client) -> int:
    print("\n先列出课程，只处理你本次选择的范围。需要登录时，请在学校页面自行完成认证。")
    courses = client.list_courses()
    _show_courses(courses)
    if not courses:
        return 0
    course_ids = _select_courses(courses)
    if not course_ids:
        return 0
    print("\n本次选择：")
    for course in courses:
        if course.id in course_ids:
            print(f"  {course.name}")
    items = client.plan(course_ids)
    _show_plan(items, client.discovery_errors)
    if not items:
        return 1 if client.discovery_errors else 0
    choice = input("\n输入 d 开始下载分类；输入 p 或直接回车仅保留本次预览：").strip().lower()
    if choice != "d":
        print("本次仅预览，未执行文件下载。")
        return 0
    report = client.sync(course_ids)
    _show_report(report)
    return 0 if report.status.upper() == "SUCCEEDED" else 1


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        options = {}
        if hasattr(args, "output"):
            options["output_dir"] = args.output
        if hasattr(args, "data_dir"):
            options["data_dir"] = args.data_dir
        options["interactive"] = not getattr(args, "non_interactive", False)
        settings = Settings(**options)
        if args.command is None:
            print("Unitflow · 课程下载与分类向导")
            print(f"资料目录：{settings.output_dir}")
            output = input("回车使用此目录，或输入其他资料目录：").strip().strip('"')
            if output:
                settings = replace(settings, output_dir=Path(output))

        # Import after argument parsing so --help remains usable before dependencies are prepared.
        from .service import SyncClient

        with SyncClient(settings, on_progress=_progress) as client:
            try:
                if args.command is None:
                    return _wizard(client)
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
                report = client.sync(course_ids)
                _show_report(report)
                return 0 if report.status.upper() == "SUCCEEDED" else 1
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
        print("\n运行环境尚未准备完整；请先运行仓库根目录的 setup-course-sync.cmd。", file=sys.stderr)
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
