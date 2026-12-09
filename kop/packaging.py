"""Turn whatever a plugin publishes on GitHub into a zip that unzips to exactly one plugin folder."""

from __future__ import annotations

import hashlib
import io
import re
import stat
import zipfile
from dataclasses import dataclass

MAX_UNCOMPRESSED = 400 * 1024 * 1024
MAX_ENTRIES = 20000
META = "_meta.lua"
LICENSE_RE = re.compile(r"^(licen[cs]e|copying)", re.I)


class PackagingError(Exception):
    pass


@dataclass
class Package:
    filename: str
    folder: str
    data: bytes
    sha256: str
    size: int


def safe_version(version: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", version)


def _check_entry(info: zipfile.ZipInfo) -> None:
    name = info.filename
    if "\\" in name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise PackagingError(f"unsafe path in zip: {name!r}")
    if any(part == ".." for part in name.split("/")):
        raise PackagingError(f"unsafe path in zip: {name!r}")
    if stat.S_ISLNK(info.external_attr >> 16):
        raise PackagingError(f"symlink in zip: {name!r}")


def _copy_entry(zin: zipfile.ZipFile, info: zipfile.ZipInfo, zout: zipfile.ZipFile, target: zipfile.ZipInfo,
                budget: int) -> int:
    """Stream one entry across, counting real bytes: headers can lie about sizes."""
    written = 0
    with zin.open(info) as src, zout.open(target, "w", force_zip64=True) as dst:
        while chunk := src.read(64 * 1024):
            written += len(chunk)
            if written > info.file_size or written > budget:
                raise PackagingError(f"{info.filename}: larger than its header says or than the size limit")
            dst.write(chunk)
    return written


def find_plugin_dir(names: list[str]) -> str:
    dirs = [n[: -len(META)].rstrip("/") for n in names if n == META or n.endswith("/" + META)]
    if not dirs:
        raise PackagingError("no _meta.lua in the archive")

    def depth(d: str) -> int:
        return d.count("/") + 1 if d else 0

    return min(dirs, key=lambda d: (depth(d), not d.lower().endswith(".koplugin"), d))


def package(src: bytes, fallback_folder: str, version: str, license_file: tuple[str, bytes] | None) -> Package:
    try:
        zin = zipfile.ZipFile(io.BytesIO(src))
        infos = zin.infolist()
    except zipfile.BadZipFile as e:
        raise PackagingError(f"not a zip file: {e}") from e
    if len(infos) > MAX_ENTRIES:
        raise PackagingError(f"too many entries ({len(infos)})")
    for info in infos:
        _check_entry(info)
    if sum(i.file_size for i in infos) > MAX_UNCOMPRESSED:
        raise PackagingError("archive too large when unpacked")

    plugin_dir = find_plugin_dir([i.filename for i in infos if not i.is_dir()])
    base = plugin_dir.rsplit("/", 1)[-1]
    folder = base if base.lower().endswith(".koplugin") else fallback_folder
    lead = plugin_dir + "/" if plugin_dir else ""

    out = io.BytesIO()
    has_license = False
    total = 0
    try:
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in infos:
                if info.is_dir() or not info.filename.startswith(lead):
                    continue
                rel = info.filename[len(lead):]
                if "/" not in rel and LICENSE_RE.match(rel):
                    has_license = True
                target = zipfile.ZipInfo(f"{folder}/{rel}", date_time=info.date_time)
                target.compress_type = zipfile.ZIP_DEFLATED
                target.external_attr = (stat.S_IFREG | 0o644) << 16
                total += _copy_entry(zin, info, zout, target, MAX_UNCOMPRESSED - total)
            if license_file and not has_license:
                zout.writestr(f"{folder}/{license_file[0]}", license_file[1])
    except (zipfile.BadZipFile, RuntimeError, ValueError, EOFError) as e:
        raise PackagingError(f"could not read the archive: {e}") from e

    data = out.getvalue()
    return Package(filename=f"{folder}-{safe_version(version)}.zip", folder=folder, data=data,
                   sha256=hashlib.sha256(data).hexdigest(), size=len(data))
