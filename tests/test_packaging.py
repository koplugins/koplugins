import hashlib
import io
import zipfile

import pytest

from kop.packaging import PackagingError, find_plugin_dir, package, safe_version
from tests.helpers import zip_bytes

META = {"_meta.lua": "return {name='x'}", "main.lua": "--"}


def names(pkg):
    return sorted(zipfile.ZipFile(io.BytesIO(pkg.data)).namelist())


def test_release_folder_kept():
    p = package(zip_bytes({"simpleui.koplugin/_meta.lua": "", "simpleui.koplugin/main.lua": ""}), "other.koplugin", "v1.4", None)
    assert p.folder == "simpleui.koplugin" and p.filename == "simpleui.koplugin-v1.4.zip"


def test_branch_zip_renamed():
    p = package(zip_bytes({"simpleui-main/_meta.lua": "", "simpleui-main/main.lua": ""}), "simpleui.koplugin", "v1", None)
    assert names(p) == ["simpleui.koplugin/_meta.lua", "simpleui.koplugin/main.lua"]


def test_folder_inside_folder():
    p = package(zip_bytes({"x-1.0/bookshelf.koplugin/_meta.lua": "", "x-1.0/README.md": ""}), "x.koplugin", "v1", None)
    assert names(p) == ["bookshelf.koplugin/_meta.lua"]


def test_meta_at_zip_root_is_wrapped():
    assert names(package(zip_bytes(META), "foo.koplugin", "v1", None)) == ["foo.koplugin/_meta.lua", "foo.koplugin/main.lua"]


def test_shallowest_meta_wins_vendored_kept():
    src = zip_bytes({"r-main/foo.koplugin/_meta.lua": "", "r-main/foo.koplugin/vendor/lib/_meta.lua": ""})
    assert names(package(src, "foo.koplugin", "v1", None)) == ["foo.koplugin/_meta.lua", "foo.koplugin/vendor/lib/_meta.lua"]


def test_tie_prefers_koplugin_folder():
    assert find_plugin_dir(["r/zzz/_meta.lua", "r/a.koplugin/_meta.lua"]) == "r/a.koplugin"
    assert find_plugin_dir(["_meta.lua", "x/_meta.lua"]) == ""


def test_no_meta_raises():
    with pytest.raises(PackagingError):
        package(zip_bytes({"a/readme.md": ""}), "a.koplugin", "v1", None)


@pytest.mark.parametrize("bad", ["../evil.lua", "/abs/evil.lua", "a/../../evil.lua", "C:\\evil.lua"])
def test_unsafe_paths_rejected(bad):
    with pytest.raises(PackagingError):
        package(zip_bytes({"a/_meta.lua": "", bad: ""}), "a.koplugin", "v1", None)


def test_symlink_rejected():
    with pytest.raises(PackagingError):
        package(zip_bytes({"a/_meta.lua": ""}, symlinks={"a/link": "/etc/passwd"}), "a.koplugin", "v1", None)


def test_zip_bomb_rejected(monkeypatch):
    monkeypatch.setattr("kop.packaging.MAX_UNCOMPRESSED", 10)
    with pytest.raises(PackagingError):
        package(zip_bytes({"a/_meta.lua": "x" * 100}), "a.koplugin", "v1", None)


def test_too_many_entries_rejected(monkeypatch):
    monkeypatch.setattr("kop.packaging.MAX_ENTRIES", 2)
    with pytest.raises(PackagingError):
        package(zip_bytes({"a/_meta.lua": "", "a/b": "", "a/c": ""}), "a.koplugin", "v1", None)


def test_not_a_zip_rejected():
    with pytest.raises(PackagingError):
        package(b"<html>not found</html>", "a.koplugin", "v1", None)


def test_license_added_only_when_missing():
    assert "a.koplugin/LICENSE" in names(package(zip_bytes({"a/_meta.lua": ""}), "a.koplugin", "v1", ("LICENSE", b"MIT")))
    p = package(zip_bytes({"a/_meta.lua": "", "a/COPYING": "GPL"}), "a.koplugin", "v1", ("LICENSE", b"MIT"))
    assert "a.koplugin/LICENSE" not in names(p)


def test_checksum_and_safe_filename():
    p = package(zip_bytes({"a/_meta.lua": ""}), "a.koplugin", "v1.4/beta", None)
    assert p.filename == "a.koplugin-v1.4-beta.zip" and p.size == len(p.data)
    assert p.sha256 == hashlib.sha256(p.data).hexdigest()
    assert safe_version("v 2.0 (rc1)") == "v-2.0-rc1-"


def lying_zip(real_size: int, claimed: int) -> bytes:
    """A zip whose headers claim `claimed` bytes for an entry that really inflates to `real_size`."""
    data = bytearray(zip_bytes({"a/_meta.lua": "", "a/big.bin": b"\0" * real_size}))
    import struct
    i = data.find(b"PK\x01\x02")
    while i != -1:
        name_len = struct.unpack_from("<H", data, i + 28)[0]
        if data[i + 46:i + 46 + name_len] == b"a/big.bin":
            struct.pack_into("<I", data, i + 24, claimed)
        i = data.find(b"PK\x01\x02", i + 4)
    j = data.find(b"PK\x03\x04")
    while j != -1:
        name_len = struct.unpack_from("<H", data, j + 26)[0]
        if data[j + 30:j + 30 + name_len] == b"a/big.bin":
            struct.pack_into("<I", data, j + 22, claimed)
        j = data.find(b"PK\x03\x04", j + 4)
    return bytes(data)


def test_size_lying_zip_rejected_without_inflating_it():
    import tracemalloc
    src = lying_zip(real_size=60 * 1024 * 1024, claimed=10)
    tracemalloc.start()
    with pytest.raises(PackagingError):
        package(src, "a.koplugin", "v1", None)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 20 * 1024 * 1024
