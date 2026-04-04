#!/usr/bin/env python3
from __future__ import annotations

import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

# Hard-coded comparison roots. Edit these if your local folder or S3 prefix differs.
LOCAL_FOLDER = Path("docs")
S3_PREFIX = "docs/"


@dataclass(frozen=True)
class FileDiff:
    kind: str
    path: str
    local_size: int | None = None
    s3_size: int | None = None


def build_local_file_map(local_folder: Path, s3_prefix: str) -> dict[str, int]:
    if not local_folder.is_dir():
        raise FileNotFoundError(f"Local folder not found: {local_folder}")

    normalized_prefix = s3_prefix.strip("/")
    key_prefix = f"{normalized_prefix}/" if normalized_prefix else ""
    local_files: dict[str, int] = {}

    for path in local_folder.rglob("*"):
        if not path.is_file():
            continue
        relative_key = path.relative_to(local_folder).as_posix()
        local_files[f"{key_prefix}{relative_key}"] = path.stat().st_size

    return local_files


def build_s3_file_map(s3_client, bucket_name: str, s3_prefix: str) -> dict[str, int]:
    s3_files: dict[str, int] = {}
    paginator = s3_client.get_paginator("list_objects_v2")

    for page in paginator.paginate(Bucket=bucket_name, Prefix=s3_prefix):
        for obj in page.get("Contents", []):
            key = str(obj.get("Key", ""))
            if not key or key.endswith("/"):
                continue
            s3_files[key] = int(obj.get("Size", 0) or 0)

    return s3_files


def compare_file_maps(
    local_files: dict[str, int],
    s3_files: dict[str, int],
) -> list[FileDiff]:
    diffs: list[FileDiff] = []

    for path in sorted(set(local_files) | set(s3_files), key=str.casefold):
        local_size = local_files.get(path)
        s3_size = s3_files.get(path)

        if local_size is None:
            diffs.append(FileDiff(kind="S3_ONLY", path=path, s3_size=s3_size))
        elif s3_size is None:
            diffs.append(FileDiff(kind="LOCAL_ONLY", path=path, local_size=local_size))
        elif local_size != s3_size:
            diffs.append(
                FileDiff(
                    kind="SIZE_MISMATCH",
                    path=path,
                    local_size=local_size,
                    s3_size=s3_size,
                )
            )

    return diffs


def print_diffs(diffs: Iterable[FileDiff]) -> int:
    count = 0
    for diff in diffs:
        count += 1
        if diff.kind == "SIZE_MISMATCH":
            print(
                f"{diff.kind} {diff.path} "
                f"local_size={diff.local_size} s3_size={diff.s3_size}"
            )
        elif diff.kind == "LOCAL_ONLY":
            print(f"{diff.kind} {diff.path} local_size={diff.local_size}")
        else:
            print(f"{diff.kind} {diff.path} s3_size={diff.s3_size}")
    return count


def main() -> None:
    from portal_config import ConfigError, load_portal_config

    try:
        config = load_portal_config()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    try:
        local_files = build_local_file_map(LOCAL_FOLDER, S3_PREFIX)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc

    import boto3

    s3_client = boto3.client("s3", region_name=config.region)
    s3_files = build_s3_file_map(s3_client, config.bucket_name, S3_PREFIX)
    diff_count = print_diffs(compare_file_maps(local_files, s3_files))

    if diff_count == 0:
        print(
            f"No differences found between {LOCAL_FOLDER} and "
            f"s3://{config.bucket_name}/{S3_PREFIX}"
        )


if __name__ == "__main__":
    main()
