"""Local bundle identities, workflow registration and owned daily links."""

import fcntl
import hashlib
import json
import os
import re
import stat
import subprocess
import tomllib
from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from uuid import uuid4

_MARKER = ".outtray-id"
_AGENT = dict(
    name="agent", root="agent", skill="outtray", reader=True, identity="native"
)


def _component(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[\w-][\w.+-]*", value):
        raise ValueError(f"Invalid Outtray path component: {value!r}")
    return value


def handlers(root: Path) -> list[dict]:
    config = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    path = config / "outtray/handlers.toml"
    result = [_AGENT.copy()]
    if path.exists():
        with path.open("rb") as f:
            entries = tomllib.load(f).get("handlers", [])
        if not isinstance(entries, list):
            raise ValueError("Expected [[handlers]] in handlers.toml")
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("Expected [[handlers]] in handlers.toml")
            for key in ("name", "skill", "root"):
                _component(entry.get(key))
            entry.setdefault("reader", False)
            entry.setdefault("identity", "opaque")
            if not isinstance(entry["reader"], bool) or entry["identity"] not in (
                "native",
                "delegated",
                "opaque",
            ):
                raise ValueError("Invalid handler capabilities")
            if entry["root"] == "archive" or any(
                entry["root"] == other["root"]
                or {entry["name"], entry["skill"]} & {other["name"], other["skill"]}
                for other in result
            ):
                raise ValueError(f"Conflicting handler: {entry['name']}")
            result.append(entry)
    for entry in result:
        if (root / entry["root"]).is_symlink():
            raise ValueError(f"Handler root must not be a symlink: {entry['root']}")
    return result


def dispatch(root: Path, workflow: str = "agent", path: Path | None = None) -> dict:
    entries = handlers(root)
    if path is not None:
        relative = path.resolve().relative_to(root.resolve())
        for entry in entries:
            if relative.parts and relative.parts[0] == entry["root"]:
                if workflow not in ("agent", entry["name"], entry["skill"]):
                    raise ValueError("Workflow conflicts with existing owner")
                return entry
        raise ValueError("Path outside registered handler roots")
    for entry in entries:
        if workflow in (entry["name"], entry["skill"]):
            return entry
    raise ValueError(f"Unknown Outtray workflow: {workflow}")


def _native_bundles(root):
    for entry in handlers(root):
        if entry["identity"] != "native":
            continue
        base = root / entry["root"]
        if not base.exists():
            continue
        for workspace in base.iterdir():
            if workspace.is_symlink() or not workspace.is_dir():
                continue
            for bundle in workspace.iterdir():
                if bundle.is_symlink() or not bundle.is_dir():
                    continue
                marker = bundle / _MARKER
                if marker.is_symlink() or not marker.is_file():
                    continue
                if marker.stat().st_size <= 34:
                    identity = marker.read_bytes().strip()
                    if re.fullmatch(b"[0-9a-f]{32}", identity):
                        yield bundle, identity.decode()


def locate(root: Path, bundle_id: str) -> Path:
    if not re.fullmatch("[0-9a-f]{32}", bundle_id):
        raise ValueError("Invalid Outtray bundle ID")
    matches = [p for p, identity in _native_bundles(root) if identity == bundle_id]
    if not matches:
        raise FileNotFoundError(f"Unknown bundle: {bundle_id}")
    if len(matches) > 1:
        raise ValueError(f"Duplicate bundle ID: {bundle_id}")
    return matches[0]


def agent_bundles(root: Path) -> dict[Path, str]:
    bundles = dict(_native_bundles(root))
    counts = Counter(bundles.values())
    valid = {}
    for folder, identity in bundles.items():
        if folder.parent.parent != root / "agent" or counts[identity] != 1:
            continue
        try:
            _validate_name(folder.parent.name, folder.name)
        except ValueError:
            continue
        valid[folder] = identity
    return valid


def bundle_fingerprint(
    bundle: Path, identity: str, revisions: tuple[tuple[str, str], ...]
) -> str:
    if bundle.resolve(strict=True) != bundle:
        raise ValueError("Bundle path changed")
    digest = hashlib.sha256(json.dumps([identity, revisions]).encode())

    def visit(path):
        info = path.lstat()
        digest.update(os.fsencode(path))
        digest.update(
            f"\0{info.st_dev}:{info.st_ino}:{info.st_ctime_ns}:{info.st_size}\0".encode()
        )
        if stat.S_ISDIR(info.st_mode):
            for child in sorted(path.iterdir()):
                visit(child)

    visit(bundle)
    return digest.hexdigest()


@contextmanager
def _daily(root):
    base = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state")
    state = base / "outtray" / hashlib.sha256(os.fsencode(root.resolve())).hexdigest()
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = state / "today.json"
    with (state / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        entries = json.loads(path.read_text()) if path.exists() else {}
        try:
            yield entries
        finally:
            temp = state / "today.tmp"
            temp.write_text(json.dumps(entries, ensure_ascii=False))
            temp.replace(path)


def _owned(root, entries):
    for name, record in list(entries.items()):
        link = root / _component(name)
        try:
            info = link.lstat()
            if (
                info.st_ino == record["ino"]
                and info.st_ctime_ns == record["ctime"]
                and link.is_symlink()
                and str(link.readlink()) == record["target"]
            ):
                yield link, record
                continue
        except FileNotFoundError:
            pass
        del entries[name]


def _pin(root, entries, bundle):
    target = bundle.relative_to(root)
    today = date.today().isoformat()
    for link, record in _owned(root, entries):
        if record["target"] == str(target):
            record["day"] = today
            return link
    label = _component(bundle.name)
    number = 1
    while True:
        link = root / (label if number == 1 else f"{label}-{number}")
        try:
            link.symlink_to(target, target_is_directory=True)
            break
        except FileExistsError:
            number += 1
    info = link.lstat()
    entries[link.name] = dict(
        ino=info.st_ino, ctime=info.st_ctime_ns, day=today, target=str(target)
    )
    return link


def touch_today(root: Path, bundle: Path) -> Path:
    root, bundle = root.resolve(), bundle.resolve(strict=True)
    dispatch(root, path=bundle)
    if not bundle.is_dir() or len(bundle.relative_to(root).parts) < 2:
        raise ValueError("Expected a folder under a handler root")
    with _daily(root) as entries:
        return _pin(root, entries, bundle)


def clean_today(root: Path) -> list[Path]:
    removed = []
    with _daily(root) as entries:
        for link, record in _owned(root, entries):
            if record["day"] < date.today().isoformat():
                link.unlink()
                removed.append(link)
                del entries[link.name]
    return removed


def _validate_name(workspace, name):
    _component(workspace)
    _component(name)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}_.+", name):
        raise ValueError("Expected YYYY-MM-DD_slug")
    date.fromisoformat(name[:10])


def _destination(root, workspace, name):
    _validate_name(workspace, name)
    folder = root / "agent" / workspace
    if (root / "agent").is_symlink() or folder.is_symlink():
        raise ValueError("Destination must not traverse a symlink")
    folder.mkdir(parents=True, exist_ok=True)
    return folder / name


def _unpin(root, entries, source, *, descendants=False):
    relative = source.relative_to(root)
    for link, record in _owned(root, entries):
        target = Path(record["target"])
        if target == relative or (descendants and target.is_relative_to(relative)):
            link.unlink()
            del entries[link.name]


class ShortcutCleanupError(OSError):
    pass


def trash(root: Path, resolve: Callable[[], Path]) -> None:
    moved = False
    try:
        with _daily(root) as entries:
            source = resolve()
            if (
                source.resolve(strict=True) != source
                or source.parent.parent != root / "agent"
            ):
                raise ValueError("Bundle path changed")
            result = subprocess.run(["gio", "trash", "--", source], capture_output=True)
            if result.returncode or os.path.lexists(source):
                raise OSError("Could not trash bundle")
            moved = True
            _unpin(root, entries, source, descendants=True)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        if moved:
            raise ShortcutCleanupError(source) from exc
        raise


def create(root: Path, workspace: str, slug: str) -> Path:
    with _daily(root) as entries:
        bundle = _destination(root, workspace, f"{date.today()}_{_component(slug)}")
        bundle.mkdir()
        (bundle / _MARKER).write_text(uuid4().hex + "\n")
        _pin(root, entries, bundle)
        return bundle


def move(root: Path, bundle_id: str, workspace: str, name: str) -> Path:
    with _daily(root) as entries:
        source = locate(root, bundle_id)
        if source.parent.parent != root / "agent":
            raise ValueError("Use the owning handler to move this bundle")
        target = _destination(root, workspace, name)
        if source != target:
            if os.path.lexists(target):
                raise FileExistsError(target)
            source.rename(target)
            _unpin(root, entries, source)
        _pin(root, entries, target)
        return target
