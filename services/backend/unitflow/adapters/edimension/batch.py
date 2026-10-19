"""Bounded attachment workers; all session and persistence callbacks stay on owner."""

from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import threading
import time

from . import downloader
from .models import ConnectionState, ConnectionStatus, SyncError


class _Cancellation:
    def __init__(self, user, stopped):
        self.user, self.stopped = user, stopped

    def is_set(self):
        return self.user.is_set() or self.stopped.is_set()

    def wait(self, seconds):
        deadline = time.monotonic() + seconds
        while not self.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            self.user.wait(min(remaining, 0.05))
        return True


class RequestGate:
    """One cancellable cooldown and authentication fence for the whole batch."""

    def __init__(self, cancel_event):
        self.cancel_event = cancel_event
        self.auth_paused = threading.Event()
        self.lock = threading.Lock()
        self.deadline = 0.0

    def pause_auth(self):
        with self.lock:
            self.auth_paused.set()

    def resume_auth(self):
        with self.lock:
            self.auth_paused.clear()

    def defer(self, seconds):
        with self.lock:
            self.deadline = max(self.deadline, time.monotonic() + max(0, seconds))

    def remaining(self):
        with self.lock:
            return max(0, self.deadline - time.monotonic())

    def before_attempt(self):
        while not self.cancel_event.is_set():
            if self.auth_paused.is_set():
                return False
            remaining = self.remaining()
            if remaining <= 0:
                return True
            self.cancel_event.wait(min(remaining, 0.05))
        return False

    def submit(self, executor, args):
        # Linearise submission with a worker's first auth/429 observation.
        with self.lock:
            if self.cancel_event.is_set() or self.auth_paused.is_set() or time.monotonic() < self.deadline:
                return None
            return executor.submit(downloader.fetch, *args)


def _result(future):
    try:
        return future.result()
    except Exception:
        return False, {"status": "failed", "error_code": "download_failed", "error": "Attachment download failed"}


def run_downloads(items, concurrency, cancel_event, prepare, complete, recover, on_wait=None):
    """Prepare/complete/recover run only in the calling session-owner thread.

    Workers receive plain file/request data and only execute downloader.fetch.
    An authentication fence drains work before one coordinated recovery.
    """
    if type(concurrency) is not int or not 1 <= concurrency <= 5:
        raise ValueError("Download concurrency must be an integer from 1 to 5.")
    pending, active, auth = deque(items), {}, []
    stopped = threading.Event()
    cancellation = _Cancellation(cancel_event, stopped)
    gate = RequestGate(cancellation)
    recovered, error, last_wait = False, None, 0.0

    with ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="unitflow-download") as executor:
        try:
            while pending or active or auth:
                if cancel_event.is_set():
                    pending.clear()
                    for item, _ in auth:
                        complete(item, False, {"status": "cancelled", "error_code": "cancelled", "error": "Download cancelled"})
                    auth.clear()

                if auth and not active and not cancel_event.is_set():
                    if not recovered:
                        recovered = True
                        recover()
                        retry = [item for item, _ in auth]
                    else:
                        actual = [(item, info) for item, info in auth if info.get("error_code") != "batch_auth_paused"]
                        if any(info.get("http_status") != 403 for _, info in actual):
                            raise SyncError(ConnectionStatus(ConnectionState.NEEDS_LOGIN, "SESSION_EXPIRED",
                                                             "School login is still required; no more attachments will be started."))
                        for item, info in actual:
                            complete(item, False, {**info, "status": "failed", "error_code": "attachment_access_denied",
                                                   "error": "Attachment access is still denied after checking the session. Check your school permissions."})
                        retry = [item for item, info in auth if info.get("error_code") == "batch_auth_paused"]
                    auth.clear()
                    gate.resume_auth()
                    pending.extendleft(reversed(retry))

                remaining = gate.remaining()
                if remaining and gate.deadline > last_wait:
                    last_wait = gate.deadline
                    if on_wait:
                        on_wait(remaining)

                while (pending and len(active) < concurrency and not cancel_event.is_set()
                       and not gate.auth_paused.is_set() and not gate.remaining()):
                    item = pending.popleft()
                    url, destination, headers, options, baseline = prepare(item)
                    options = {**options, "_cancel_event": cancellation, "_request_gate": gate}
                    future = gate.submit(executor, (url, destination, headers, options, baseline))
                    if future is None:
                        pending.appendleft(item)
                        break
                    active[future] = item

                if active:
                    done, _ = wait(active, timeout=0.05, return_when=FIRST_COMPLETED)
                    # Consume the whole completed set before considering replacement work.
                    for future in done:
                        item = active.pop(future)
                        ok, info = _result(future)
                        if info.get("status") == "auth-required":
                            gate.pause_auth()
                            auth.append((item, info))
                        else:
                            complete(item, ok, info)
                elif pending and not cancel_event.is_set():
                    cancellation.wait(min(gate.remaining(), 0.05))
        except BaseException as exc:
            error = exc
        finally:
            stopped.set()
            # Keep the output lock and owner callbacks alive until every worker ends.
            for future, item in active.items():
                ok, info = _result(future)
                if info.get("status") == "auth-required":
                    continue
                try:
                    complete(item, ok, info)
                except Exception as exc:
                    error = error or exc
    if error is not None:
        raise error
