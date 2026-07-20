"""Minimal, dependency-free PEP 517 wheel backend for offline installation."""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import zipfile
from pathlib import Path
from typing import Any


NAME = "orbitmesh-support-assistant"
VERSION = "0.1.0"
WHEEL_STEM = "orbitmesh_support_assistant-0.1.0"
DIST_INFO = f"{WHEEL_STEM}.dist-info"


def get_requires_for_build_wheel(
    config_settings: dict[str, Any] | None = None,
) -> list[str]:
    """Declare that building the wheel requires only the standard library."""
    del config_settings
    return []


def build_wheel(
    wheel_directory: str,
    config_settings: dict[str, Any] | None = None,
    metadata_directory: str | None = None,
) -> str:
    """Build a pure-Python wheel containing the OrbitMesh package."""
    del config_settings, metadata_directory
    wheel_name = f"{WHEEL_STEM}-py3-none-any.whl"
    wheel_path = Path(wheel_directory) / wheel_name
    source_root = Path(__file__).resolve().parents[1]
    package_root = source_root / "orbitmesh"

    contents: dict[str, bytes] = {}
    for source_path in sorted(package_root.rglob("*.py")):
        archive_path = source_path.relative_to(source_root).as_posix()
        contents[archive_path] = source_path.read_bytes()
    contents[f"{DIST_INFO}/METADATA"] = _metadata()
    contents[f"{DIST_INFO}/WHEEL"] = _wheel_metadata()

    records: list[tuple[str, str, str]] = []
    with zipfile.ZipFile(wheel_path, "w", compression=zipfile.ZIP_DEFLATED) as wheel:
        for archive_path, data in contents.items():
            wheel.writestr(archive_path, data)
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
            records.append((archive_path, f"sha256={digest.decode('ascii')}", str(len(data))))
        record_path = f"{DIST_INFO}/RECORD"
        wheel.writestr(record_path, _record_file(records, record_path))
    return wheel_name


def _metadata() -> bytes:
    return (
        "Metadata-Version: 2.1\n"
        f"Name: {NAME}\n"
        f"Version: {VERSION}\n"
        "Summary: Corpus-grounded OrbitMesh support assistant\n"
        "Requires-Python: >=3.9\n"
        "\n"
    ).encode()


def _wheel_metadata() -> bytes:
    return (
        "Wheel-Version: 1.0\n"
        "Generator: orbitmesh-offline-backend\n"
        "Root-Is-Purelib: true\n"
        "Tag: py3-none-any\n"
        "\n"
    ).encode()


def _record_file(records: list[tuple[str, str, str]], record_path: str) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerows([*records, (record_path, "", "")])
    return output.getvalue().encode()
