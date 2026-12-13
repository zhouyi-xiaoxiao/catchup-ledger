"""Durable local JSON storage with a single writer and crash-safe replacement."""
from __future__ import annotations
import fcntl, json, os, shutil, tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from .models import Ledger, SCHEMA_VERSION

class StoreError(Exception):
    """Raised when a ledger cannot be read or written safely."""

class LedgerStore:
    def __init__(self, path):
        self.path = Path(path).expanduser()
        self.lock_path = self.path.with_name(self.path.name + ".lock")
        self.backup_path = self.path.with_name(self.path.name + ".bak")

    def exists(self): return self.path.exists()

    def load(self):
        if not self.path.exists(): return Ledger()
        try:
            with self.path.open("r", encoding="utf-8") as handle: raw = json.load(handle)
            if not isinstance(raw, dict): raise ValueError("top-level JSON value is not an object")
            if int(raw.get("schema_version", SCHEMA_VERSION)) > SCHEMA_VERSION: raise StoreError("ledger schema is newer than this program")
            return Ledger.from_dict(raw)
        except StoreError: raise
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc: raise StoreError("cannot read ledger: %s" % exc) from exc

    @contextmanager
    def locked(self) -> Iterator[Ledger]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+", encoding="utf-8") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            ledger = self.load()
            try:
                yield ledger
                self.save(ledger)
            finally: fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    def save(self, ledger):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists(): shutil.copy2(self.path, self.backup_path)
        payload = json.dumps(ledger.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        fd, temporary = tempfile.mkstemp(prefix=".%s." % self.path.name, dir=str(self.path.parent), text=True)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload); handle.flush(); os.fsync(handle.fileno())
            os.replace(temporary, self.path)
            directory_fd = os.open(str(self.path.parent), os.O_RDONLY)
            try: os.fsync(directory_fd)
            finally: os.close(directory_fd)
        except Exception:
            try: os.unlink(temporary)
            except OSError: pass
            raise

    def initialize(self, overwrite=False):
        if self.exists() and not overwrite: return self.load()
        ledger = Ledger(); self.save(ledger); return ledger
