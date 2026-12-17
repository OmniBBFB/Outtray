"""Explicit, reversible migration. Defaults to a dry run."""

import argparse
import os
from pathlib import Path

NAMES = ("documents", "materials", "prototypes", "rule-engine-mvp")


def migrate(root, apply=False, restore=False):
    archive = root / "archive"
    if archive.is_symlink() or (archive.exists() and not archive.is_dir()):
        raise ValueError("Unexpected archive target")
    changes = []
    for name in NAMES:
        old, new = root / name, archive / name
        if restore:
            old, new = new, old
        if not os.path.lexists(old):
            continue
        if old.is_symlink() or not old.is_dir() or os.path.lexists(new):
            raise ValueError(f"Migration conflict: {name}")
        changes.append((old, new))
    for old, new in changes:
        print(f"{old} -> {new}")
    rewrites = []
    for old, new in changes:
        for path in old.rglob("*"):
            if not path.is_symlink() or path.readlink().is_absolute():
                continue
            target = Path(os.path.abspath(path.parent / path.readlink()))
            for before, after in changes:
                if target.is_relative_to(before):
                    target = after / target.relative_to(before)
                    break
            dest = new / path.relative_to(old)
            ref = os.path.relpath(target, dest.parent)
            if ref != str(path.readlink()):
                print(f"Retarget {dest} -> {ref}")
                rewrites.append((dest, path.readlink(), ref))
    if apply:
        archive.mkdir(exist_ok=True)
        done = []
        updated = []

        def retarget(path, target):
            tmp = path.with_name(f".outtray-link-{os.getpid()}")
            tmp.symlink_to(target)
            tmp.replace(path)

        try:
            for old, new in changes:
                old.rename(new)
                done.append((old, new))
            for dest, prev, ref in rewrites:
                retarget(dest, ref)
                updated.append((dest, prev))
        except OSError:
            for dest, prev in reversed(updated):
                retarget(dest, prev)
            for old, new in reversed(done):
                new.rename(old)
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.home() / "outputs")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--restore", action="store_true")
    a = parser.parse_args()
    migrate(a.root, a.apply, a.restore)
