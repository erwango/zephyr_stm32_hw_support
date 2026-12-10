#!/usr/bin/env python3
"""Compare hal_stm32's STM32Cube package versions with ST's GitHub tags."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")
README_VERSION_RE = re.compile(r"^Status:\s*\n\s*version\s+(v?\d+\.\d+\.\d+)", re.MULTILINE)
README_REPOSITORY_RE = re.compile(
    r"^URL:\s*\n\s*(https://github\.com/STMicroelectronics/[^/\s]+)(?:\.git)?\s*$",
    re.MULTILINE,
)


def parse_version(version: str) -> tuple[int, int, int] | None:
    """Return a semantic version tuple, accepting ST's optional ``v`` prefix."""
    match = VERSION_RE.fullmatch(version)
    if match is None:
        return None
    return tuple(int(part) for part in match.groups())


def read_package_metadata(series_dir: Path) -> dict[str, str] | None:
    """Read package name, current version, and upstream URL from its README."""
    readme = series_dir / "README"
    if not readme.is_file():
        return None

    text = readme.read_text()
    version_match = README_VERSION_RE.search(text)
    repository_match = README_REPOSITORY_RE.search(text)
    if version_match is None or repository_match is None:
        return None

    package_name = text.splitlines()[0].strip()
    return {
        "package": package_name,
        "hal_version": version_match.group(1).removeprefix("v"),
        "repository": repository_match.group(1),
    }


def latest_official_version(repository: str) -> str | None:
    """Find the highest semantic version tag published by the official repo."""
    result = subprocess.run(
        ["git", "ls-remote", "--tags", "--refs", f"{repository}.git"],
        check=True,
        capture_output=True,
        text=True,
    )
    versions = []
    for line in result.stdout.splitlines():
        _, _, ref = line.partition("\t")
        tag = ref.removeprefix("refs/tags/")
        parsed = parse_version(tag)
        if parsed is not None:
            versions.append((parsed, tag.removeprefix("v")))
    if not versions:
        return None
    return max(versions)[1]


def compare_versions(hal_version: str, latest_version: str | None) -> str:
    """Classify package alignment for the dashboard's version cell."""
    if latest_version is None:
        return "unknown"

    hal = parse_version(hal_version)
    latest = parse_version(latest_version)
    if hal is None or latest is None:
        return "unknown"
    if hal == latest:
        return "up_to_date"
    if hal[:2] == latest[:2]:
        return "patch_difference"
    if hal[0] == latest[0]:
        return "minor_difference"
    return "major_difference"


def series_name_from_directory(series_dir: Path) -> str | None:
    """Map a hal_stm32 directory name to its STM32 series name."""
    name = series_dir.name
    if name.endswith("xx"):
        return name[:-1]
    if name.endswith("x"):
        return name
    return None


def build_report(hal_root: Path) -> dict:
    """Build package status data for every series directory in hal_stm32."""
    packages_by_repository: dict[str, str | None] = {}
    series_packages = {}

    for series_dir in sorted((hal_root / "stm32cube").iterdir()):
        if not series_dir.is_dir():
            continue
        series_name = series_name_from_directory(series_dir)
        if series_name is None:
            continue

        metadata = read_package_metadata(series_dir)
        if metadata is None:
            print(
                f"warning: no STM32Cube package metadata found for {series_name}",
                file=sys.stderr,
            )
            continue

        repository = metadata["repository"]
        if repository not in packages_by_repository:
            packages_by_repository[repository] = latest_official_version(repository)
        latest_version = packages_by_repository[repository]
        series_packages[series_name] = {
            **metadata,
            "latest_version": latest_version,
            "status": compare_versions(metadata["hal_version"], latest_version),
        }

    try:
        hal_commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=hal_root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except subprocess.CalledProcessError:
        hal_commit = None

    return {
        "hal_stm32_commit": hal_commit,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "series": series_packages,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hal-stm32-path", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)

    report = build_report(args.hal_stm32_path)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"wrote {args.output} ({len(report['series'])} series)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
