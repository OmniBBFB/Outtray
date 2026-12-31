"""Return registered, expired deliveries to the desktop trash."""

import sqlite3
import time
from contextlib import closing
from pathlib import Path

from . import storage


def _protected(root: Path, roots: list[Path], data: Path) -> set[Path]:
    from .reader import scan_reports

    reports, _, keep = scan_reports(root, roots, strict=True)
    database = data / "reader.sqlite3"
    if database.exists():
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
            keep.update(
                row[0] for row in db.execute("SELECT DISTINCT report FROM notes")
            )
    return {
        root.joinpath(*path.relative_to(root).parts[:3])
        for key, paths in reports.items()
        if key in keep or len(paths) != 1
        for path in paths
    }


class _Skip(Exception):
    """The package changed or acquired a reference before trashing."""


def expire(root: Path, roots: list[Path], data: Path, *, dry_run: bool) -> list[Path]:
    if not (root / "tmp").is_dir():
        return []
    now = time.time()
    expired = []
    for bundle, identity in sorted(storage.agent_bundles(root).items()):
        if bundle.parent.parent != root / "tmp":
            continue
        deadline = storage.expires_at(bundle)
        if deadline is None or deadline > now:
            continue

        def resolve():
            if (
                storage.agent_bundles(root).get(bundle) != identity
                or storage.expires_at(bundle) != deadline
                or bundle in _protected(root, roots, data)
            ):
                raise _Skip
            return bundle

        try:
            if dry_run:
                resolve()
            else:
                storage.trash(root, resolve)
        except _Skip:
            continue
        expired.append(bundle)
    return expired
