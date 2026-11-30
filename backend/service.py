from __future__ import annotations

import copy
import json
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from .school_connection import SchoolConnection
from .client_storage import SCAN_INTERVALS, DownloadFolderError, check_download_folder, read_client_state, write_client_state
from .credentials import PasswordStore
from .password_display import PasswordDisplay
from .onboarding import SchoolOnboarding
from unitflow.adapters.edimension.models import ConnectionState, SyncError, SyncReport
from unitflow_otp.contracts import OtpError
from unitflow_otp.bindings import BindingStore
from unitflow_otp.school import school_scope


DEMO_COURSES = [
    {"id": "demo-ml", "name": "Machine Learning · 机器学习", "code": "示例课程"},
    {"id": "demo-design", "name": "Innovation by Design · 创新设计", "code": "示例课程"},
    {"id": "demo-computing", "name": "Computational Thinking · 计算思维", "code": "示例课程"},
]
BUSY = {"running", "waiting_auth"}
SCHOOL_SETTINGS = ("outputDir", "intervalMinutes", "lastScan", "autoScan", "autoScanPaused", "scanScheduleAnchor")


class TaskBusy(Exception):
    pass


@dataclass(frozen=True)
class ScanRequest:
    account: str | None
    course_ids: tuple[str, ...]
    output_dir: Path


class DemoService:
    def __init__(self, root: Path, *, password_parent=None):
        self.password_display = PasswordDisplay(password_parent)
        self.root = root.resolve()
        self.state_file = self.root / ".unitflow" / "client.json"
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="unitflow-school")
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self._startup_check_cancel = None
        self.connection = None
        self.on_materials_saved = None
        self._queued_downloads = set()
        self.paused_scan: tuple[ScanRequest, dict] | None = None
        self.scan_planned = False
        self.confirm_binding = threading.Event()
        self.timer = None
        self.closed = False
        self.state = {
            "mode": "school", "account": "", "connected": False, "sessionCheck": None,
            "courses": [], "selectedCourseIds": [],
            "outputDir": str(self.root / "Course Materials"),
            "intervalMinutes": 1440, "autoScan": False, "autoScanPaused": False,
            "lastScan": None, "nextScan": None, "scanScheduleAnchor": None,
            "task": {"status": "idle", "phase": "", "message": "连接学校账号，开始同步课程资料。", "completed": 0, "total": 0},
            "history": [],
            "bindingStatus": "unconfigured", "passwordSaved": False, "onboarding": None,
        }
        saved, self.state["storageMessage"] = read_client_state(self.state_file)
        for key in ("outputDir", "history", "autoScan", "autoScanPaused", "scanScheduleAnchor"):
            if key in saved:
                self.state[key] = saved[key]
        if saved.get("intervalMinutes") in SCAN_INTERVALS:
            self.state["intervalMinutes"] = saved["intervalMinutes"]
        self.school_account = saved.get("account", "")
        self.pending_account = saved.get("pendingAccount", "")
        self.passwords = PasswordStore(self.root, saved.get("disabledPasswordAccounts", []))
        self.state["account"] = self.school_account or self.pending_account
        self.state["lastScan"] = self._account_last_scan(self.school_account)
        if self.state["scanScheduleAnchor"] is None:
            self.state["scanScheduleAnchor"] = self._last_success(self.school_account)
        self.school_auth_root = Path(saved.get("authRoot") or self.root / ".unitflow" / "auth")
        self.school_courses = saved.get("courses", [])
        self.school_selection = saved.get("selectedCourseIds", [])
        self.school_settings = {key: self.state[key] for key in SCHOOL_SETTINGS}
        self.school_connected = False
        self.school_courses_hidden = False
        self.state.update(courses=self.school_courses, selectedCourseIds=self.school_selection)
        self._refresh_account_status()

    def active_school_manifest(self):
        with self.lock:
            if self.school_account and self._is_current_school_account(self.school_account):
                return self.root / ".unitflow" / "accounts" / school_scope(self.school_account).key / "manifest.json"

    def snapshot(self):
        with self.lock:
            result = copy.deepcopy(self.state)
        result["history"] = [entry for entry in result["history"] if entry["mode"] == result["mode"]
                             and (entry["mode"] == "demo" or entry.get("account") == result["account"])]
        return result

    def start_session_check(self):
        with self.lock:
            if self.closed or not self.school_account or self._startup_check_cancel is not None:
                return
            self._startup_check_cancel = threading.Event()
            if self._schedule():
                # The due scan checks the current account in its own background session.
                return
            self.state["sessionCheck"] = "checking"
            return self.worker.submit(self._check_saved_session, self.school_account, self._startup_check_cancel)

    def _check_saved_session(self, account, cancel):
        if cancel.is_set():
            return
        connected = False
        check = "unavailable"
        try:
            connection = SchoolConnection(self.root, account, cancel=cancel, interactive=False)
            status = connection.probe_saved_session()
            if status is None or status.state == ConnectionState.NEEDS_LOGIN:
                check = "needs_login"
            elif status.state == ConnectionState.VALID:
                connected, check = True, None
            elif status.code == "ACCOUNT_MISMATCH":
                check = "mismatch"
        except Exception:
            # An unavailable browser, profile or network leaves the cached courses usable.
            pass
        with self.lock:
            if not self.closed and not cancel.is_set():
                self.school_connected = connected
                self.state.update(connected=connected, sessionCheck=check)

    def _clear_session_check(self):
        if self._startup_check_cancel is not None:
            self._startup_check_cancel.set()
        self.state["sessionCheck"] = None

    def _account_last_scan(self, account):
        return next((entry["time"] for entry in self.state["history"]
                     if entry["mode"] == "school" and entry.get("account") == account), None)

    def _last_success(self, account):
        for entry in self.state["history"]:
            if entry["mode"] == "school" and entry.get("account") == account and entry["status"] == "succeeded":
                try:
                    moment = datetime.fromisoformat(entry["time"])
                except (TypeError, ValueError):
                    continue
                return moment.replace(tzinfo=moment.tzinfo or timezone.utc).isoformat()
        return None

    def _is_current_school_account(self, account):
        return self.state["mode"] == "school" and self.state["account"].casefold() == account.casefold()

    def connect(self, account: str, password: str | None, mode: str, auth_root: Path | None,
                remember_password: bool = False, *, use_saved_password: bool = False, enable_auto_scan: bool = False):
        with self.lock:
            saved_password = (self._form_saved_password(account, password, remember_password, use_saved_password)
                              if mode == "school" else None)
            keep_auto_scan = mode == "school" and account == self.school_account and self.state["autoScan"]
            self._begin("正在连接学校账号。" if mode == "school" else "正在准备示例课程。")
            self._stop_timer()
            if mode == "school":
                self.state.update(self.school_settings)
            self.state.update(mode=mode, account=account if mode == "school" else "示例体验",
                              connected=False, courses=[], selectedCourseIds=[], autoScan=keep_auto_scan,
                              autoScanPaused=keep_auto_scan and self.state["autoScanPaused"],
                              lastScan=None, onboarding=None, bindingStatus="unconfigured", bindingMessage="",
                              passwordSaved=mode == "school" and self._is_current_school_account(account) and self.state["passwordSaved"])
            if mode == "school":
                self.state["lastScan"] = self._account_last_scan(account)
                auth_root = auth_root or (self.school_auth_root if account == self.school_account
                                          else self.root / ".unitflow" / "auth")
            else:
                self.state["scanScheduleAnchor"] = None
        return self.worker.submit(self._run_connect, account, password, saved_password, mode, auth_root,
                                  remember_password, enable_auto_scan)

    def _form_saved_password(self, account, password, remember_password, use_saved_password):
        if password:
            return None
        if not use_saved_password:
            if remember_password:
                raise ValueError("请输入用于后续自动重登的学校密码，或取消保存密码。")
            return None
        self._require_idle()
        if not remember_password or not self._is_current_school_account(account):
            raise ValueError("无法为本次连接使用已保存的密码，请输入当前学校账号的密码。")
        try:
            saved_password = self.passwords.load(account)
        except (OtpError, OSError, UnicodeError):
            saved_password = None
        self.state["passwordSaved"] = bool(saved_password)
        if not saved_password:
            raise ValueError("无法读取已保存的学校密码，请重新输入。")
        return saved_password

    def restore_school(self):
        with self.lock:
            if self.state["task"]["status"] in BUSY:
                raise TaskBusy("请等待当前任务结束，或先停止任务再返回学校资料。")
            if self.state["mode"] == "school":
                self._refresh_account_status()
                if self.timer is None:
                    self._schedule()
                return
            self._stop_timer()
            self._restore_school_state(self.school_connected)
            self.state["onboarding"] = None
            self.state["task"] = {"status": "idle", "phase": "", "completed": 0, "total": 0,
                                  "message": "已返回学校资料。" if self.school_account else "连接学校账号，开始同步课程资料。"}
            self._schedule()

    def start_onboarding(self, account: str, password: str | None, remember_password: bool,
                         resume_verification: bool = False, *, use_saved_password: bool = False,
                         enable_auto_scan: bool = False):
        with self.lock:
            saved_password = self._form_saved_password(account, password, remember_password, use_saved_password)
            keep_auto_scan = account == self.school_account and self.state["autoScan"]
            keep_session = account == self.school_account and self.school_connected
            message = ("正在继续验证已保存的绑定，无需重新解绑。" if resume_verification else
                       "正在打开学校登录，账号密码会自动填写；额外验证请本人完成。"
                       if password or saved_password else "请在学校窗口输入账号密码并完成首次验证。")
            self._require_idle()
            if self.state["mode"] == "school" and self.state["account"] == account and self.state["bindingStatus"] == "unavailable":
                self._refresh_account_status()
                if self.state["bindingStatus"] == "unavailable":
                    raise ValueError(self.state["bindingMessage"])
            self._save(pending_account=account)
            self._begin(message)
            self._stop_timer()
            self.confirm_binding.clear()
            self.state.update(self.school_settings)
            self.state.update(mode="school", account=account, connected=False, courses=[],
                              selectedCourseIds=[], autoScan=keep_auto_scan, autoScanPaused=keep_auto_scan and self.state["autoScanPaused"],
                              lastScan=self._account_last_scan(account), bindingStatus="unconfigured", bindingMessage="",
                              passwordSaved=self._is_current_school_account(account) and self.state["passwordSaved"],
                              onboarding={"step": "verify" if resume_verification else "login", "message": message,
                                          "enableAutoScan": enable_auto_scan})
        return self.worker.submit(self._run_onboarding, account, password, saved_password, remember_password,
                                  resume_verification, keep_session, enable_auto_scan)

    def confirm_onboarding(self):
        with self.lock:
            step = (self.state["onboarding"] or {}).get("step")
            task = self.state["task"]
            if step in ("verify", "done") or (task["status"] == "partial" and task["phase"] == "ONBOARDING"):
                return
            if step != "confirm":
                raise ValueError("请先在学校完成验证器设置，再确认。")
            self.confirm_binding.set()

    def forget_password(self):
        with self.lock:
            if self.state["task"]["status"] in BUSY:
                raise TaskBusy("请先停止当前任务，再移除已保存的密码。")
            if not self.school_account:
                raise ValueError("尚未配置学校账号。")
            self.password_display.hide()
            self.passwords.delete(self.school_account)
            self.state["passwordSaved"] = False

    def display_password(self, account, bounds):
        with self.lock:
            self.password_display.hide()
            current = self.school_account
            if (self.closed or not current or not account or not account.isascii()
                    or account.strip().lower() != current.lower() or not self._is_current_school_account(current)
                    or not self.state["passwordSaved"]):
                return False
            try:
                password = self.passwords.load(current)
                return bool(password and self.password_display.show(password, bounds))
            except (OtpError, OSError, UnicodeError):
                return False

    def _reject_password(self, account):
        with self.lock:
            self.password_display.hide()
            self.passwords.reject(account)
            self.state["passwordSaved"] = False

    def scan(self, course_ids: list[str], output_dir: Path):
        with self.lock:
            self._require_idle()
            self._check_output_directory(output_dir)
            if self.state["bindingStatus"] == "unavailable":
                raise ValueError(self.state["bindingMessage"])
            if not self.state["connected"] and self.state["bindingStatus"] != "ready" and not self.state["courses"]:
                raise ValueError("请先连接学校账号或进入示例体验。")
            available = {course["id"] for course in self.state["courses"]}
            if not course_ids or not set(course_ids) <= available:
                raise ValueError("请至少选择一门当前列表中的课程。")
            self._begin("正在检查所选课程的资料。")
            self.state["onboarding"] = None
            self._stop_timer()
            self.state.update(selectedCourseIds=list(course_ids), outputDir=str(output_dir))
            account = self.state["account"] if self.state["mode"] == "school" else None
            return self.worker.submit(self._run_scan, ScanRequest(account, tuple(course_ids), output_dir))

    def resume_scan(self):
        with self.lock:
            if self.paused_scan is None:
                raise TaskBusy("当前没有等待本人验证的扫描。")
            request, summary = self.paused_scan
            self.paused_scan = None
            self.state["task"].update(status="waiting_auth", phase="SCAN_MANUAL_AUTH",
                                      message="正在打开学校窗口。请在窗口中完成验证，随后会继续下载所选课程的资料。")
            return self.worker.submit(self._run_scan, request, manual=True, previous_summary=summary)

    def settings(self, changes: dict):
        with self.lock:
            if self.state["task"]["status"] in BUSY:
                raise TaskBusy("请等待当前任务结束，或先停止任务。")
            if "outputDir" in changes:
                self._check_output_directory(Path(changes["outputDir"]))
                check_download_folder(Path(changes["outputDir"]))
            if changes.get("autoScan"):
                if not changes.get("selectedCourseIds", self.state["selectedCourseIds"]):
                    raise ValueError("请先连接学校并选择课程，再开启自动扫描。")
                if self.state["mode"] == "school" and self.state["bindingStatus"] != "ready":
                    raise ValueError(self.state["bindingMessage"] or "请先验证 Unitflow 自动登录，再开启自动扫描。")
            if "selectedCourseIds" in changes:
                available = {course["id"] for course in self.state["courses"]}
                if not set(changes["selectedCourseIds"]) <= available:
                    raise ValueError("所选课程不在当前列表中，请重新选择。")
            previous = self.state.copy()
            if "autoScan" in changes and (not changes["autoScan"] or not self.state["autoScan"]):
                self.state["autoScanPaused"] = False
            self.state.update(changes)
            if not self.state["selectedCourseIds"]:
                self.state["autoScan"] = False
                self.state["autoScanPaused"] = False
            try:
                self._save()
            except OSError:
                self.state = previous
                raise
            self._schedule()

    def _check_output_directory(self, directory):
        output = directory.resolve()
        data = (self.root / ".unitflow").resolve()
        if output.is_relative_to(data) or data.is_relative_to(output):
            raise DownloadFolderError("资料保存位置不能与 Unitflow 数据目录重叠，请选择独立的资料文件夹。")

    def disconnect(self):
        with self.lock:
            if self.state["task"]["status"] in BUSY:
                raise TaskBusy("请先停止当前任务，再断开连接。")
            self._clear_session_check()
            self.password_display.hide()
            self._stop_timer()
            if self.state["mode"] == "school":
                self.school_connected = False
                self.school_courses_hidden = True
                self._disable_school_schedule()
            self.state.update(connected=False, courses=[], selectedCourseIds=[], autoScan=False,
                              autoScanPaused=False, onboarding=None)
            self.state["task"].update(status="idle", message="连接已断开。", phase="", completed=0, total=0)
        self.worker.submit(self._close_connection)

    def stop(self):
        with self.lock:
            self._clear_session_check()
            self.cancel.set()
            self._stop_timer()
            if not self.closed:
                if self.state["mode"] == "school":
                    self._disable_school_schedule()
                self.state.update(autoScan=False, autoScanPaused=False)
            self.state["onboarding"] = None
            if self.paused_scan is not None:
                _, summary = self.paused_scan
                self.paused_scan = None
                self._finish_scan("cancelled", summary)
            elif self.state["task"]["status"] in BUSY:
                self.state["task"]["message"] = "正在停止，已完成的文件会保留。"

    def close(self):
        with self.lock:
            self.closed = True
            self.password_display.hide()
        self.stop()
        self.worker.submit(self._close_connection)
        self.worker.shutdown(wait=True)

    def _require_idle(self):
        if self.state["task"]["status"] in BUSY:
            raise TaskBusy("已有任务正在进行，请等待或停止它。")

    def _begin(self, message):
        self._require_idle()
        self._clear_session_check()
        self.password_display.hide()
        self.cancel.clear()
        self.state["task"] = {"status": "running", "phase": "STARTING", "message": message, "completed": 0, "total": 0}

    def _run_connect(self, account, password, saved_password, mode, auth_root, remember_password, enable_auto_scan):
        try:
            self._close_connection()
            if mode == "demo":
                courses = copy.deepcopy(DEMO_COURSES)
            else:
                self.connection = SchoolConnection(self.root, account, password or saved_password, auth_root,
                                                   self.cancel, self._progress,
                                                   password_provider=lambda: self.passwords.load(account) if remember_password else None)
                courses = [{"id": c.id, "name": c.name, "code": "eDimension"} for c in self.connection.connect()]
                if not courses:
                    self._close_connection()
            with self.lock:
                if self.cancel.is_set():
                    self._close_connection()
                    self._failed_message("连接已停止。")
                    return
                if mode == "school":
                    self._confirm_school(account, auth_root, courses, remember_password, password)
                    if enable_auto_scan:
                        self._enable_verified_schedule()
                else:
                    self.state.update(connected=True, courses=courses, selectedCourseIds=[])
                    self._save()
                if mode == "school" and courses:
                    message = "请选择需要同步的课程。若学校窗口已打开，请保留到首次下载完成。"
                else:
                    message = "请选择需要同步的课程。" if courses else "学校账号已连接，当前没有可同步的课程。"
                self.state["task"].update(status="succeeded", phase="CONNECTED", message=message)
                self._schedule()
        except (SyncError, OtpError, OSError, ValueError) as error:
            self._failed(error, reused_account=account if saved_password else None)
            self._close_connection()
        except Exception:
            self._failed_message("连接未完成，请重新连接。")
            self._close_connection()
        finally:
            if mode == "school" and self.state["task"]["status"] in {"failed", "cancelled"}:
                self._restore_after_attempt(account, bool(saved_password))
            password = saved_password = None

    def _run_onboarding(self, account, password, saved_password, remember_password, resume_verification,
                        keep_session, enable_auto_scan):
        try:
            self._close_connection()
            flow = SchoolOnboarding(self.root, account, password=password or saved_password, cancel=self.cancel,
                                    on_event=self._onboarding_event, confirm=self.confirm_binding,
                                    resume_verification=resume_verification)
            verified_courses = flow.run()
            courses = [{"id": c.id, "name": c.name, "code": "eDimension"} for c in verified_courses]
            with self.lock:
                if self.cancel.is_set():
                    self._failed_message("设置已暂停，下次可以继续。")
                    return
                self._confirm_school(account, self.root / ".unitflow" / "auth", courses, remember_password, password)
                if flow.manual_session:
                    self.state["onboarding"] = None
                    self.state["task"].update(status="partial", phase="ONBOARDING", enableAutoScan=enable_auto_scan,
                                              message="学校已确认本次登录，Unitflow 自动登录仍待验证。请继续验证已保存的 OTP 绑定。")
                    return
                if enable_auto_scan:
                    self._enable_verified_schedule()
                self.state["onboarding"] = {"step": "done", "message": "验证器已连接，之后扫描会在后台完成登录。"}
                message = ("验证器设置完成，自动扫描已开启。" if self.state["autoScan"] and not self.state["autoScanPaused"] else
                           "验证器设置完成，请选择需要同步的课程。" if courses else
                           "验证器设置完成，当前没有可同步的课程。")
                self.state["task"].update(status="succeeded", phase="CONNECTED", message=message)
                self._schedule()
        except (SyncError, OtpError, OSError, ValueError) as error:
            with self.lock:
                if isinstance(error, SyncError) and error.status.code == "OTP_WINDOW_REJECTED" and not self.cancel.is_set():
                    if account == self.school_account:
                        self.state.update(connected=keep_session, courses=self.school_courses,
                                          selectedCourseIds=self.school_selection)
                    self._refresh_account_status(self.root / ".unitflow" / "auth")
                    self.state.update(onboarding=None)
                    self.state["task"].update(status="partial", phase="ONBOARDING", enableAutoScan=enable_auto_scan,
                                              message=error.status.message)
                else:
                    self._failed(error, reused_account=account if saved_password else None)
            self._close_connection()
        except Exception as error:
            stage = (self.state["onboarding"] or {}).get("step", "login")
            self._record_onboarding_error(error, stage)
            self._failed_message("尚未在新会话中完成学校账号的自动登录验证。" if stage == "verify"
                                 else "设置尚未完成，请重新打开连接向导继续。")
            self._close_connection()
        finally:
            with self.lock:
                if self.state["onboarding"] and self.state["onboarding"]["step"] != "done":
                    self.state["onboarding"] = None
            if self.state["task"]["status"] in {"failed", "cancelled"}:
                self._restore_after_attempt(account, bool(saved_password), keep_session=keep_session)
            password = saved_password = None

    def _confirm_school(self, account, auth_root, courses, remember_password, password):
        self.password_display.hide()
        if remember_password and password:
            self.passwords.save(account, password)
        elif not remember_password:
            self.passwords.delete(account)
        available = {course["id"] for course in courses}
        selection = [cid for cid in self.school_selection if cid in available] if account == self.school_account else []
        if account != self.school_account:
            self.state["scanScheduleAnchor"] = self._last_success(account)
        if not selection:
            self.state.update(autoScan=False, autoScanPaused=False)
        self.state.update(connected=True, courses=courses, selectedCourseIds=selection)
        self._refresh_account_status(auth_root)
        pending = "" if self.pending_account == account else self.pending_account
        self._save(confirmed_auth_root=auth_root, pending_account=pending)

    def _enable_verified_schedule(self):
        if self.state["bindingStatus"] == "ready" and self.state["selectedCourseIds"]:
            self.state.update(autoScan=True, autoScanPaused=False)
            self._save()

    def _record_onboarding_error(self, error, stage):
        # Browser exceptions can include credentials or page contents; retain only code locations.
        record = {"time": datetime.now(timezone.utc).isoformat(), "stage": stage,
                  "exceptionType": type(error).__name__,
                  "frames": [{"file": Path(frame.filename).name, "line": frame.lineno,
                              "function": frame.name} for frame in traceback.extract_tb(error.__traceback__)]}
        try:
            directory = self.root / ".local"
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "onboarding-error.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _onboarding_event(self, event):
        with self.lock:
            if self.cancel.is_set():
                return
            self.state["onboarding"] = {**event, "enableAutoScan": bool(self.state["onboarding"]["enableAutoScan"])}
            running = event["step"] in {"verify", "done"} and not event.get("needsUserAction")
            self.state["task"].update(status="running" if running else "waiting_auth",
                                      phase="ONBOARDING", message=event["message"])

    def _background_connection(self, account):
        return SchoolConnection(self.root, account, auth_root=self.school_auth_root,
                                cancel=self.cancel, on_progress=self._progress,
                                password_provider=lambda: self.passwords.load(account), interactive=False)

    def _refresh_account_status(self, auth_root=None):
        self.state.update(bindingStatus="unconfigured", bindingMessage="", passwordSaved=False)
        account = self.state["account"]
        if not account:
            return
        try:
            self.state["passwordSaved"] = self.passwords.has(account)
            directory = auth_root or self.school_auth_root
            if directory != self.root / ".unitflow" / "auth" and not directory.is_dir():
                raise FileNotFoundError(directory)
            store = BindingStore(directory)
            scope = school_scope(account)
            self.state["bindingStatus"] = ("pending" if store.has_pending(scope) else
                                           "ready" if store.has_active(scope) else "unconfigured")
        except (OtpError, OSError) as error:
            self.state.update(bindingStatus="unavailable", bindingMessage=(
                "本机验证器正在被其他任务占用。请待任务结束后重新检查。"
                if isinstance(error, OtpError) and error.code == "BINDING_BUSY" else
                "暂时无法读取本机学校凭据。请检查绑定目录和访问权限后重新检查。"))

    def _restore_school_state(self, connected=False):
        with self.lock:
            self.school_connected = connected
            self.school_courses_hidden = False
            self.state.update(mode="school", account=self.school_account or self.pending_account,
                              connected=connected, courses=self.school_courses,
                              selectedCourseIds=self.school_selection)
            self.state.update(self.school_settings)
            self._refresh_account_status()

    def _restore_after_attempt(self, account, reused_password, *, keep_session=False):
        with self.lock:
            self._restore_school_state(keep_session or (self.school_connected and account != self.school_account))
            if reused_password and account.casefold() in self.passwords.disabled_accounts:
                try:
                    self._save()
                except OSError:
                    self.state["storageMessage"] = "无法保存密码失效状态，请检查程序目录的写入权限并重新输入学校密码。"
            if not self.cancel.is_set():
                self._schedule()

    def _run_scan(self, request, manual=False, previous_summary=None):
        self._queued_downloads.clear()
        summary = previous_summary or _scan_summary({})
        message = None
        failures = []
        try:
            self._save()
            if self.cancel.is_set():
                self._finish_scan("cancelled", summary)
                return
            check_download_folder(request.output_dir)
            if request.account is None:
                saved = []
                try:
                    summary = self._demo_scan(request.course_ids, request.output_dir, saved)
                finally:
                    self._queue_downloads(request.output_dir, saved)
                status = "cancelled" if self.cancel.is_set() else "succeeded"
            else:
                report = self._school_scan(request, manual)
                self._queue_downloads(request.output_dir, (result.item.destination for result in report.items
                    if result.status in {"downloaded", "updated", "unchanged", "baseline-established", "skipped"}))
                self._update_scan_session(report)
                request = self._apply_course_list(request, report)
                if not manual and report.connection_status and report.connection_status.code == "INVALID_CREDENTIALS":
                    self._reject_password(request.account)
                if report.items or report.status == "SUCCEEDED" or previous_summary is None:
                    summary = _scan_summary(report.summary)
                if self._pause_for_verification(request, report, summary):
                    return
                status = report.status.lower()
                failures = [{"name": item.item.destination.name, "reason": _download_failure_reason(item)}
                            for item in report.items
                            if item.status in {"failed", "unexpected-content", "auth-required", "conflict"}]
                if report.connection_status:
                    message = report.connection_status.message
                    if report.connection_status.code == "BUSY":
                        if self.scan_planned:
                            message = "资料保存位置正被其他任务使用。请等待任务完成或更改资料保存位置。"
                            self.state["task"]["errorKind"] = "outputDir"
                        else:
                            message = "本机账号正在执行其他同步任务，请待任务结束后重试。"
                elif report.discovery_errors:
                    if any(error.get("stage") == "STORAGE" for error in report.discovery_errors):
                        message = "无法写入资料文件或同步记录。请检查磁盘空间、目录权限和文件占用。"
                        self.state["task"]["errorKind"] = "outputDir"
                    else:
                        message = "部分资料未完成，请查看学校连接状态后重试。"
                elif failures:
                    message = "资料下载失败，请在同步记录查看文件与原因；已完成的文件会保留。"
            self._finish_scan(status, summary, message, failures)
        except DownloadFolderError as error:
            self.state["task"]["errorKind"] = "outputDir"
            self._finish_scan("failed", summary, str(error))
        except (SyncError, OtpError, OSError, ValueError) as error:
            self._failed(error)
            self._finish_scan(self.state["task"]["status"], summary, self.state["task"]["message"], failures)
        except Exception:
            self._failed_message("扫描未完成，请重新连接后重试。")
            self._finish_scan("failed", summary, self.state["task"]["message"], failures)

    def _school_scan(self, request, manual):
        self.scan_planned = False
        if manual:
            connection = SchoolConnection(self.root, request.account, cancel=self.cancel,
                                          on_progress=self._progress, interactive=True)
        elif self.connection is not None:
            connection, self.connection = self.connection, None
        else:
            connection = self._background_connection(request.account)
        try:
            scan = connection.scan_manual if manual else connection.scan
            return scan(request.course_ids, request.output_dir)
        except SyncError as error:
            status = "CANCELLED" if error.status.code == "CANCELLED" else "FAILED"
            return SyncReport(status, (), connection_status=error.status)
        finally:
            connection.close()

    def _update_scan_session(self, report):
        reason = report.connection_status
        if reason and reason.code == "ACCOUNT_MISMATCH":
            check = "mismatch"
        elif reason and reason.state == ConnectionState.NEEDS_LOGIN:
            check = "needs_login"
        elif reason and reason.code in {"NETWORK_ERROR", "INVALID_IDENTITY_RESPONSE", "PERMISSION_DENIED", "ORIGIN_MISMATCH"}:
            # The school identity provider uses different codes from course and file requests.
            check = "unavailable"
        elif report.status == "SUCCEEDED" or report.refreshed_courses is not None:
            check = None
        else:
            return
        with self.lock:
            self.state.update(connected=check is None, sessionCheck=check)

    def _pause_for_verification(self, request, report, summary):
        reason = report.connection_status
        if (report.status not in {"FAILED", "PARTIAL"} or reason is None
                or reason.state != ConnectionState.NEEDS_LOGIN
                or reason.code not in {"NEEDS_USER_ACTION", "INVALID_CREDENTIALS", "SESSION_EXPIRED", "LOGIN_REDIRECT", "LOGIN_PAGE"}):
            return False
        with self.lock:
            if self.cancel.is_set():
                return False
            self.state["autoScanPaused"] = self.state["autoScan"]
            self._save()
            self.paused_scan = request, summary
            self._stop_timer()
            message = ("学校未接受已保存的账号或密码，已停止使用该密码。请在学校窗口重新登录。"
                       if reason.code == "INVALID_CREDENTIALS" else
                       "后台尚未确认当前学校账号的登录状态。本次课程选择和保存位置已保留。")
            self.state["task"].update(status="waiting_auth", phase="SCAN_NEEDS_AUTH",
                                      message=message, checkedBeforeVerification=self.state["task"]["completed"])
            return True

    def _apply_course_list(self, request, report):
        if report.refreshed_courses is None:
            return request
        with self.lock:
            previous = {course["id"]: course["name"] for course in self.state["courses"]}
            courses = [{"id": course.id, "name": course.name, "code": "eDimension"} for course in report.refreshed_courses]
            available = {course["id"] for course in courses}
            selected = tuple(cid for cid in request.course_ids if cid in available)
            self.state.update(courses=courses, selectedCourseIds=list(selected))
            if report.removed_course_ids:
                names = "、".join(previous.get(cid, cid) for cid in report.removed_course_ids)
                notice = f"以下所选课程已不在学校列表中：{names}。"
                self.state["task"]["courseNotice"] = self.state["task"].get("courseNotice", "") + notice
            if not selected:
                self.state.update(autoScan=False, autoScanPaused=False)
            return ScanRequest(request.account, selected, request.output_dir)

    def _queue_downloads(self, output_dir, paths, *, retry_at_end=False):
        if self.on_materials_saved is None:
            return
        paths = tuple(dict.fromkeys(path for path in paths if path not in self._queued_downloads))
        if paths:
            try:
                self.on_materials_saved(output_dir, paths)
                self._queued_downloads.update(paths)
            except Exception:
                if retry_at_end:
                    return
                # The files are already on disk. Index failures must not change the download result.
                with self.lock:
                    notice = "未能安排课件索引。请重新同步，或在「设置 → 资料与检索」中更新索引。"
                    previous = self.state["task"].get("courseNotice", "")
                    if notice not in previous:
                        self.state["task"]["courseNotice"] = previous + notice

    def _demo_scan(self, course_ids, output_dir, saved):
        summary = {"downloaded": 0, "updated": 0, "skipped": 0, "failed": 0}
        selected = [course for course in DEMO_COURSES if course["id"] in course_ids]
        total = len(selected) * 2
        completed = 0
        for course in selected:
            for week in (1, 2):
                if self.cancel.wait(0.3):
                    return summary
                filename = f"Week {week} - Demo notes.md"
                target = output_dir / "Unitflow 示例资料" / course["id"] / f"Week {week}" / filename
                content = f"# {course['name']}\n\nUnitflow 示例资料 · 第 {week} 周\n\n这是程序自带的演示文件，不是学校课件。\n\n用于体验课程选择、资料保存与重复扫描。\n"
                if target.exists():
                    summary["skipped"] += 1
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content, encoding="utf-8")
                    summary["downloaded"] += 1
                    self._queue_downloads(output_dir, (target,), retry_at_end=True)
                saved.append(target)
                completed += 1
                with self.lock:
                    self.state["task"].update(status="running", phase="DOWNLOADING", completed=completed, total=total,
                                              message=f"正在生成示例资料：{filename}")
        return summary

    def _progress(self, event):
        with self.lock:
            if event.phase in {"PLANNED", "DOWNLOADING"}:
                self.scan_planned = True
            if event.phase == "SCAN_AUTH":
                self.state["task"].setdefault("authNotes", []).append(event.message)
            waiting = event.phase in {"WAITING_AUTH", "WAITING_OKTA_VERIFY"}
            self.state["task"].update(status="waiting_auth" if waiting else "running",
                                      phase=event.phase, message=event.message)
            if event.total is not None:
                self.state["task"].update(completed=event.completed, total=event.total)
            output_dir = self.state["outputDir"]
        saved_path = getattr(event, "saved_path", None)
        if saved_path is not None:
            self._queue_downloads(Path(output_dir), (saved_path,), retry_at_end=True)

    def _finish_scan(self, status, summary, message=None, failures=None):
        now = datetime.now(timezone.utc).isoformat()
        with self.lock:
            if self.cancel.is_set():
                status, message = "cancelled", None
            messages = {"succeeded": "同步完成，资料已保存。", "partial": "部分资料未完成，已完成的文件会保留。",
                        "cancelled": "任务已停止，已完成的文件会保留。", "failed": "同步失败，请检查学校连接后重试。"}
            self.state["task"].update(status=status, phase="FINISHED")
            if message:
                self.state["task"]["message"] = message
            elif status in messages:
                self.state["task"]["message"] = messages[status]
            self.state["lastScan"] = now
            self.state["history"].insert(0, {"id": uuid4().hex, "time": now, "status": status,
                                              "summary": summary, "mode": self.state["mode"], "failures": failures or []})
            if self.state["mode"] == "school":
                self.state["history"][0]["account"] = self.state["account"]
            if message:
                self.state["history"][0]["message"] = message
            if self.state["task"].get("courseNotice"):
                self.state["history"][0]["courseNotice"] = self.state["task"]["courseNotice"]
            if self.state["task"].get("authNotes"):
                self.state["history"][0]["authNotes"] = list(self.state["task"]["authNotes"])
            current = self.state["history"][0]
            owned = [entry for entry in self.state["history"] if entry["mode"] == current["mode"]
                     and entry.get("account") == current.get("account")]
            if len(owned) > 50:
                self.state["history"].remove(owned[-1])
            if status == "succeeded":
                self.state["scanScheduleAnchor"] = now
            if not self.closed:
                if status == "cancelled":
                    self.state["autoScan"] = False
                self.state["autoScanPaused"] = self.state["autoScan"] and status != "succeeded"
            try:
                self._save()
                self._schedule()
            except OSError:
                self.state["task"].update(status="failed", message="同步记录无法保存，请检查程序目录是否可写。")
                self.state["autoScanPaused"] = self.state["autoScan"]
                self._stop_timer()

    def _failed(self, error, *, reused_account=None):
        if isinstance(error, SyncError):
            message = error.status.message
            if reused_account and error.status.code == "INVALID_CREDENTIALS":
                self._reject_password(reused_account)
                message = "学校未接受已保存的密码，请重新输入学校密码。"
            if error.status.state.value == "NEEDS_LOGIN":
                self.state["connected"] = False
        elif isinstance(error, OtpError):
            message = ("本次学校登录未能验证 Unitflow 自动登录。请重新打开绑定向导，继续验证已保存的 OTP 绑定。"
                       if error.code == "BINDING_NOT_VERIFIED" else
                       f"学校连接未完成（{error.code}），请检查账号和绑定目录。")
        else:
            message = "无法完成操作，请检查保存位置和学校连接后重试。"
        self._failed_message(message)

    def _failed_message(self, message):
        with self.lock:
            self.state["task"].update(status="cancelled" if self.cancel.is_set() else "failed", message=message)

    def _close_connection(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def _save(self, *, confirmed_auth_root=None, pending_account=None, disable_schedule=False):
        with self.lock:
            if not disable_schedule and self.state["autoScan"] and self.state["scanScheduleAnchor"] is None:
                self.state["scanScheduleAnchor"] = datetime.now(timezone.utc).isoformat()
            confirming = confirmed_auth_root is not None
            account = self.state["account"] if confirming else self.school_account
            auth_root = confirmed_auth_root or self.school_auth_root
            pending = self.pending_account if pending_account is None else pending_account
            courses, selection = self.school_courses, self.school_selection
            settings, connected = self.school_settings, self.school_connected
            if disable_schedule:
                settings = {**settings, "autoScan": False, "autoScanPaused": False}
            elif self.state["mode"] == "school":
                settings = {key: self.state[key] for key in SCHOOL_SETTINGS}
                connected = self.state["connected"]
                if confirming or not self.school_courses_hidden:
                    courses, selection = self.state["courses"], self.state["selectedCourseIds"]
            saved = {"account": account, "pendingAccount": pending, "history": self.state["history"], **settings,
                     "authRoot": str(auth_root), "courses": courses, "selectedCourseIds": selection}
            if self.passwords.disabled_accounts:
                saved["disabledPasswordAccounts"] = sorted(self.passwords.disabled_accounts)
            write_client_state(self.state_file, saved)
            self.school_account, self.school_auth_root, self.pending_account = account, auth_root, pending
            self.school_courses, self.school_selection = courses, selection
            self.school_settings, self.school_connected = settings, connected
            if confirming:
                self.school_courses_hidden = False
            self.state["storageMessage"] = ""

    def _stop_timer(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        self.state["nextScan"] = None

    def _disable_school_schedule(self):
        if self.school_settings["autoScan"]:
            try:
                self._save(disable_schedule=True)
            except OSError:
                self.school_settings.update(autoScan=False, autoScanPaused=False)
                self.state["storageMessage"] = "本次自动扫描已关闭，但设置未能保存。请在下次启动后核对。"

    def _schedule(self):
        self._stop_timer()
        if (self.closed or not self.state["autoScan"] or self.state["autoScanPaused"] or not self.state["selectedCourseIds"]
                or (self.state["mode"] == "school" and self.state["bindingStatus"] != "ready")):
            return False
        if self.state["scanScheduleAnchor"] is None:
            try:
                self._save()
            except OSError:
                self.state["storageMessage"] = "无法保存首次自动扫描时间，请检查程序目录的写入权限。"
        now = datetime.now(timezone.utc)
        due = datetime.fromisoformat(self.state["scanScheduleAnchor"]) + timedelta(minutes=self.state["intervalMinutes"])
        self.state["nextScan"] = due.isoformat()
        seconds = (due - now).total_seconds()
        if seconds <= 0 and self.state["task"]["status"] not in BUSY:
            self._scheduled_scan()
            return True
        # Recheck wall time within a minute after Windows wakes from sleep.
        timer = threading.Timer(max(0, min(seconds, 60)), lambda: self._scheduled_scan(timer))
        self.timer = timer
        timer.daemon = True
        timer.start()
        return False

    def _scheduled_scan(self, timer=None):
        with self.lock:
            if ((timer is None or timer is self.timer) and not self.closed and self.state["autoScan"] and not self.state["autoScanPaused"]
                    and self.state["task"]["status"] not in BUSY):
                if timer is not None and datetime.now(timezone.utc) < datetime.fromisoformat(self.state["nextScan"]):
                    self._schedule()
                    return
                try:
                    self.scan(self.state["selectedCourseIds"], Path(self.state["outputDir"]))
                except ValueError as error:
                    self._begin("正在检查自动扫描设置。")
                    if isinstance(error, DownloadFolderError):
                        self.state["task"]["errorKind"] = "outputDir"
                    self._finish_scan("failed", _scan_summary({}), str(error))


def _scan_summary(counts):
    return {
        "downloaded": counts.get("downloaded", 0), "updated": counts.get("updated", 0),
        "skipped": sum(counts.get(key, 0) for key in ("unchanged", "skipped", "baseline-established")),
        "failed": sum(counts.get(key, 0) for key in ("failed", "unexpected-content", "auth-required", "conflict")),
    }


def _download_failure_reason(item):
    if item.status == "conflict":
        return "本地文件与学校版本有冲突，已保留原文件，请检查后重试。"
    if item.status == "auth-required":
        return "学校登录已失效或需要验证，请恢复学校连接后重试。"
    code = item.details.get("error_code")
    if code == "http_error":
        status = item.details.get("http_status")
        if status == 404:
            return "学校中的文件已不存在或链接已失效。"
        if status == 403:
            return "学校拒绝访问此文件，请检查课程权限。"
        if status == 429:
            return "学校暂时限制下载请求，请稍后重试。"
        return "学校文件服务返回错误，请稍后重试。"
    return {
        "network_error": "网络连接失败，请检查网络后重试。",
        "file_io_error": "无法读写本地文件，请检查保存位置和文件占用。",
        "unexpected_html": "学校返回了网页而非资料文件，请检查学校连接后重试。",
        "unexpected_partial_response": "学校返回的资料不完整，请稍后重试。",
        "incomplete_download": "资料未下载完整，请稍后重试。",
        "file_too_small": "学校返回的资料文件不完整，请检查后重试。",
        "invalid_download_url": "学校提供的资料链接无效。",
        "insecure_redirect": "学校资料链接跳转异常，已停止下载。",
        "invalid_response": "学校返回的资料格式无法识别，请稍后重试。",
    }.get(code, "资料下载失败，请稍后重新扫描。")
