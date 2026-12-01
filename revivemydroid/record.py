"""Sessions and the change record.

`droidclean backup` opens a session folder, backups/<serial>/<timestamp>/, and every write command after
that appends to its changes.json. Each change is written *before* it is sent to the device, with the
value it replaces, so `droidclean restore` can undo a run that died halfway. Undoing a change that never
reached the device only sets the old value again, which is harmless.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path


class NoSession(RuntimeError):
    pass


def backups_root(override: str | None = None) -> Path:
    return Path(override or os.environ.get("DROIDCLEAN_BACKUPS") or "backups")


def serial_dir(root: Path, serial: str) -> Path:
    return root / re.sub(r"[^A-Za-z0-9._-]", "_", serial)


class Session:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.changes_file = path / "changes.json"

    # -- discovery ---------------------------------------------------------------------------
    @classmethod
    def create(cls, root: Path, serial: str) -> Session:
        path = serial_dir(root, serial) / time.strftime("%Y%m%d-%H%M%S")
        n = 1
        while path.exists():
            n += 1
            path = path.with_name(f"{path.name.split('.')[0]}.{n}")
        path.mkdir(parents=True)
        s = cls(path)
        s._write([])
        return s

    @classmethod
    def all(cls, root: Path, serial: str) -> list[Session]:
        d = serial_dir(root, serial)
        if not d.is_dir():
            return []
        return [cls(p) for p in sorted(d.iterdir()) if (p / "changes.json").is_file()]

    @classmethod
    def latest(cls, root: Path, serial: str) -> Session:
        sessions = cls.all(root, serial)
        if not sessions:
            raise NoSession(f"no backup for {serial} under {root}/: run `droidclean backup` first. "
                            "Nothing was changed on the device.")
        return sessions[-1]

    # -- the record --------------------------------------------------------------------------
    def changes(self) -> list[dict]:
        return json.loads(self.changes_file.read_text())

    def _write(self, changes: list[dict]) -> None:
        tmp = self.changes_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(changes, indent=1) + "\n")
        os.replace(tmp, self.changes_file)

    def add(self, change: dict) -> int:
        changes = self.changes()
        change = {"id": len(changes), "at": time.strftime("%Y-%m-%dT%H:%M:%S"), **change}
        changes.append(change)
        self._write(changes)
        return change["id"]

    def update(self, change_id: int, **fields) -> None:
        changes = self.changes()
        changes[change_id].update(fields)
        self._write(changes)

    def info(self) -> dict:
        f = self.path / "session.json"
        return json.loads(f.read_text()) if f.is_file() else {}

    def write_json(self, name: str, data) -> Path:
        p = self.path / name
        p.write_text(json.dumps(data, indent=1) + "\n")
        return p
