#!/usr/bin/env python3
"""Verify, apply, and restore deterministic byte patches for Street Racing Syndicate."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import sys
import tempfile
from dataclasses import dataclass

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_PATCH = REPO_ROOT / "patches" / "01-intro-bypass" / "patch.json"
DEFAULT_TARGET = pathlib.Path(
    r"C:\Program Files (x86)\Steam\steamapps\common\Street Racing Syndicate\Bin\SRS.EXE"
)


@dataclass(frozen=True)
class Hunk:
    """Single contiguous byte patch inside the target binary."""

    function: str
    va: str
    file_offset: int
    original: bytes
    patched: bytes
    description: str


@dataclass(frozen=True)
class PatchSpec:
    """Validated patch specification loaded from patch.json."""

    patch_id: str
    name: str
    target_filename: str
    target_size: int
    original_sha256: str
    patched_sha256: str
    hunks: tuple[Hunk, ...]


def parse_hex_int(value: str | int) -> int:
    """Parse an integer from decimal or 0x-prefixed hex."""
    return value if isinstance(value, int) else int(value, 0)


def sha256_bytes(data: bytes) -> str:
    """Return lowercase SHA-256 hex digest for data."""
    return hashlib.sha256(data).hexdigest().lower()


def load_patch_spec(patch_path: pathlib.Path) -> PatchSpec:
    """Load and validate a patch.json specification."""
    raw = json.loads(patch_path.read_text(encoding="utf-8"))
    target = raw["target"]
    hunks: list[Hunk] = []
    for entry in raw["hunks"]:
        orig = bytes.fromhex(entry["original_hex"])
        pat = bytes.fromhex(entry["patched_hex"])
        if len(orig) != len(pat):
            raise ValueError(
                f"Hunk at {entry['file_offset']} length mismatch: {len(orig)} vs {len(pat)}"
            )
        hunks.append(
            Hunk(
                function=entry["function"],
                va=entry["va"],
                file_offset=parse_hex_int(entry["file_offset"]),
                original=orig,
                patched=pat,
                description=entry["description"],
            )
        )
    return PatchSpec(
        patch_id=raw["id"],
        name=raw["name"],
        target_filename=target["filename"],
        target_size=int(target["size"]),
        original_sha256=target["original_sha256"].lower(),
        patched_sha256=target["patched_sha256"].lower(),
        hunks=tuple(hunks),
    )


def inspect_state(data: bytes, spec: PatchSpec) -> tuple[str, str, list[str]]:
    """Classify binary data against spec as original, patched, or mismatch."""
    digest = sha256_bytes(data)
    issues: list[str] = []
    if len(data) != spec.target_size:
        issues.append(f"size {len(data)} != expected {spec.target_size}")
        return "mismatch", digest, issues

    all_orig = True
    all_pat = True
    for idx, h in enumerate(spec.hunks, start=1):
        end = h.file_offset + len(h.original)
        if end > len(data):
            issues.append(f"hunk #{idx} (0x{h.file_offset:X}) out of range")
            all_orig = False
            all_pat = False
            continue
        actual = data[h.file_offset:end]
        if actual != h.original:
            all_orig = False
        if actual != h.patched:
            all_pat = False
        if actual != h.original and actual != h.patched:
            issues.append(
                f"hunk #{idx} ({h.function} @ 0x{h.file_offset:X}): "
                f"found {actual.hex()}, expected {h.original.hex()} or {h.patched.hex()}"
            )

    if digest == spec.original_sha256 and all_orig:
        return "original", digest, issues
    if digest == spec.patched_sha256 and all_pat:
        return "patched", digest, issues
    if all_orig:
        issues.append(f"hunks match original but SHA-256 is {digest}")
    elif all_pat:
        issues.append(f"hunks match patched but SHA-256 is {digest}")
    elif not issues:
        issues.append(f"mixed hunk states (SHA-256: {digest})")
    return "mismatch", digest, issues


def write_bytes_atomic(target: pathlib.Path, content: bytes) -> None:
    """Write content to a sibling temp file and atomically replace target."""
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=str(target.parent))
    tmp_path = pathlib.Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def cmd_status(target: pathlib.Path, spec: PatchSpec) -> int:
    """Print target state and backup status."""
    if not target.is_file():
        print(f"ERROR: target not found: {target}", file=sys.stderr)
        return 2
    data = target.read_bytes()
    state, digest, issues = inspect_state(data, spec)
    backup = target.with_name(target.name + ".bak")
    print(f"Patch:   {spec.patch_id} ({spec.name})")
    print(f"Target:  {target}")
    print(f"Size:    {len(data)} bytes (expected {spec.target_size})")
    print(f"SHA-256: {digest}")
    print(f"State:   {state}")
    if backup.is_file():
        bak_digest = sha256_bytes(backup.read_bytes())
        bak_ok = bak_digest == spec.original_sha256
        print(f"Backup:  {backup} (SHA-256 matches original: {bak_ok})")
    else:
        print(f"Backup:  not present ({backup})")
    for issue in issues:
        print(f"Note:    {issue}")
    return 0 if state in ("original", "patched") else 1


def cmd_apply(
    target: pathlib.Path,
    spec: PatchSpec,
    dry_run: bool,
    force_backup: bool,
) -> int:
    """Validate original binary, create backup if needed, and apply all hunks."""
    if not target.is_file():
        print(f"ERROR: target not found: {target}", file=sys.stderr)
        return 2
    raw = target.read_bytes()
    state, digest, issues = inspect_state(raw, spec)
    if state == "patched":
        print(f"Already patched (SHA-256: {digest}). Nothing to do.")
        return 0
    if state != "original":
        print(f"ERROR: refusing to patch target in state '{state}':", file=sys.stderr)
        for issue in issues:
            print(f"  - {issue}", file=sys.stderr)
        return 1

    buf = bytearray(raw)
    for idx, h in enumerate(spec.hunks, start=1):
        end = h.file_offset + len(h.original)
        assert buf[h.file_offset:end] == h.original
        buf[h.file_offset:end] = h.patched
        print(
            f"  [{idx}/{len(spec.hunks)}] {h.function} "
            f"(file 0x{h.file_offset:06X}, VA {h.va}): "
            f"{h.original.hex()} -> {h.patched.hex()}"
        )

    patched_bytes = bytes(buf)
    patched_digest = sha256_bytes(patched_bytes)
    if patched_digest != spec.patched_sha256:
        print(
            f"ERROR: patched SHA-256 {patched_digest} != expected {spec.patched_sha256}",
            file=sys.stderr,
        )
        return 1

    backup = target.with_name(target.name + ".bak")
    if dry_run:
        print(f"DRY RUN: verified patched SHA-256 {patched_digest}. No files modified.")
        return 0

    if not backup.exists() or force_backup:
        shutil.copy2(target, backup)
        print(f"Backup saved: {backup}")
    else:
        print(f"Backup already exists (kept): {backup}")

    write_bytes_atomic(target, patched_bytes)
    written_digest = sha256_bytes(target.read_bytes())
    if written_digest != spec.patched_sha256:
        print(f"ERROR: post-write SHA-256 mismatch: {written_digest}", file=sys.stderr)
        return 1

    print(f"Applied {spec.patch_id} successfully (SHA-256: {written_digest}).")
    return 0


def cmd_restore(target: pathlib.Path, spec: PatchSpec, dry_run: bool) -> int:
    """Restore original binary from <target>.bak after SHA-256 verification."""
    backup = target.with_name(target.name + ".bak")
    if not backup.is_file():
        print(f"ERROR: backup file not found: {backup}", file=sys.stderr)
        return 2
    bak_bytes = backup.read_bytes()
    bak_digest = sha256_bytes(bak_bytes)
    if len(bak_bytes) != spec.target_size or bak_digest != spec.original_sha256:
        print(
            f"ERROR: backup {backup} does not match expected original binary "
            f"(size={len(bak_bytes)}, sha256={bak_digest})",
            file=sys.stderr,
        )
        return 1

    if dry_run:
        print(f"DRY RUN: would restore {backup} -> {target} (SHA-256: {bak_digest}).")
        return 0

    write_bytes_atomic(target, bak_bytes)
    print(f"Restored {target} from {backup} (SHA-256: {bak_digest}).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify, apply, or restore Street Racing Syndicate binary patches."
    )
    parser.add_argument(
        "action",
        choices=("status", "apply", "restore"),
        help="Operation to perform.",
    )
    parser.add_argument(
        "--patch",
        type=pathlib.Path,
        default=DEFAULT_PATCH,
        help=f"Path to patch.json (default: {DEFAULT_PATCH})",
    )
    parser.add_argument(
        "--target",
        type=pathlib.Path,
        default=DEFAULT_TARGET,
        help=f"Path to target SRS.EXE (default: {DEFAULT_TARGET})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and simulate apply/restore without writing files.",
    )
    parser.add_argument(
        "--force-backup",
        action="store_true",
        help="Overwrite an existing .bak file during apply.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    spec = load_patch_spec(args.patch)
    if args.action == "status":
        return cmd_status(args.target, spec)
    if args.action == "apply":
        return cmd_apply(args.target, spec, dry_run=args.dry_run, force_backup=args.force_backup)
    if args.action == "restore":
        return cmd_restore(args.target, spec, dry_run=args.dry_run)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
