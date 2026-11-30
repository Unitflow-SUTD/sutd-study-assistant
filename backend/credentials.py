"""School passwords encrypted for the current Windows user and account."""

from pathlib import Path

from . import bootstrap  # noqa: F401
from unitflow_otp.school import school_scope
from unitflow_otp.vault import WindowsProtector


class PasswordStore:
    def __init__(self, root: Path, disabled_accounts=()):
        self.directory = Path(root) / ".unitflow" / "passwords"
        self.protector = WindowsProtector()
        self.disabled_accounts = set(disabled_accounts)

    def save(self, account: str, password: str) -> None:
        path = self._path(account)
        ciphertext = self.protector.protect(
            password.encode("utf-8"), b"unitflow-password-v1:" + path.stem.encode("ascii")
        )
        self.directory.mkdir(parents=True, exist_ok=True)
        path.write_bytes(ciphertext)
        self.disabled_accounts.discard(account.casefold())

    def load(self, account: str) -> str | None:
        if account.casefold() in self.disabled_accounts:
            return None
        path = self._path(account)
        if not path.exists():
            return None
        plaintext = self.protector.unprotect(
            path.read_bytes(), b"unitflow-password-v1:" + path.stem.encode("ascii")
        )
        return plaintext.decode("utf-8")

    def has(self, account: str) -> bool:
        return account.casefold() not in self.disabled_accounts and self._path(account).is_file()

    def delete(self, account: str) -> None:
        self._path(account).unlink(missing_ok=True)
        self.disabled_accounts.discard(account.casefold())

    def reject(self, account: str) -> None:
        try:
            self.delete(account)
        except OSError:
            self.disabled_accounts.add(account.casefold())

    def _path(self, account: str) -> Path:
        return self.directory / (school_scope(account).key + ".bin")
