#!/usr/bin/env python3
"""Export current Git changes into deployment/Patch_YYMMDDHHMM.

Run from the Git repository root:
    python D:\script\copy_git_changes.py
"""

import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

MANIFEST_NAME = "to.be.deleted.txt"


def git(source: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(source), *args],
        capture_output=True,
        check=True,
    )
    return result.stdout


def git_paths(source: Path, *args: str) -> set[Path]:
    raw = git(source, *args)
    return {
        Path(value.decode("utf-8", errors="surrogateescape"))
        for value in raw.split(b"\0") if value
    }


def outside_deployment(path: Path) -> bool:
    return bool(path.parts) and path.parts[0].casefold() != "deployment"


def main() -> int:
    source = Path.cwd().resolve()
    try:
        root = Path(git(source, "rev-parse", "--show-toplevel").decode().strip()).resolve()
        if root != source:
            print(f"ERROR: Run this script from the repository root: {root}", file=sys.stderr)
            return 1
        git(source, "rev-parse", "--verify", "HEAD")

        # --no-renames represents a rename as a deletion plus an addition.
        changed = git_paths(source, "diff", "HEAD", "--no-renames", "--name-only", "--diff-filter=AM", "-z")
        deleted = git_paths(source, "diff", "HEAD", "--no-renames", "--name-only", "--diff-filter=D", "-z")
        untracked = git_paths(source, "ls-files", "--others", "--exclude-standard", "-z")
    except FileNotFoundError:
        print("ERROR: Git is not installed or is not on PATH.", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode(errors="replace").strip()
        print(f"ERROR: Git command failed. {detail}", file=sys.stderr)
        return 1

    to_copy = sorted((changed | untracked), key=lambda p: p.as_posix())
    to_copy = [p for p in to_copy if outside_deployment(p)]
    deleted = sorted((p for p in deleted if outside_deployment(p)), key=lambda p: p.as_posix())

    timestamp = datetime.now().strftime("%y%m%d%H%M")
    destination = source / "deployment" / f"Patch_{timestamp}"
    if destination.exists():
        print(f"ERROR: Patch folder already exists: {destination}", file=sys.stderr)
        print("Wait until the next minute before running again.", file=sys.stderr)
        return 1

    # Verify that sources are regular files within the project (avoid symlink escapes).
    safe_files = []
    for relative in to_copy:
        item = source / relative
        if item.is_symlink() or not item.is_file() or not item.resolve().is_relative_to(source):
            print(f"[SKIPPED] {relative.as_posix()} (not a safe regular file)")
            continue
        safe_files.append(relative)

    # Avoid overwriting the deletion manifest with a copied source file.
    if Path(MANIFEST_NAME) in safe_files:
        print(f"ERROR: Source file conflicts with manifest name: {MANIFEST_NAME}", file=sys.stderr)
        return 1

    print(f"Source      : {source}")
    print(f"Destination : {destination}")
    print("=" * 60)
    destination.mkdir(parents=True)
    copied = 0
    try:
        print("[ADDED / MODIFIED / UNTRACKED]")
        for relative in safe_files:
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / relative, target)
            copied += 1
            print(f"[COPIED]  {relative.as_posix()}")

        print("\n[DELETED]")
        for relative in deleted:
            print(f"[DELETED] {relative.as_posix()}")
        manifest = destination / MANIFEST_NAME
        manifest.write_text(
            "".join(relative.as_posix() + "\n" for relative in deleted),
            encoding="utf-8",
        )
    except OSError as exc:
        print(f"ERROR: Export incomplete: {exc}", file=sys.stderr)
        return 1

    print("\n" + "=" * 60)
    print(f"Copied files  : {copied}")
    print(f"Deleted files : {len(deleted)}")
    print(f"Manifest      : {manifest}")
    print("Export completed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
