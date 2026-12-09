from kop.packaging import Package
from kop.store import FileStore


def test_store_atomic_paths(tmp_path):
    s = FileStore(tmp_path)
    pkg = Package("a.koplugin-v1.zip", "a.koplugin", b"zip", "x", 3)
    assert s.save("alice/a", pkg) == tmp_path / "alice" / "a" / "a.koplugin-v1.zip"
    assert s.path_for("alice/a", pkg.filename).read_bytes() == b"zip"
    assert s.url_for("alice/a", pkg.filename) == "/files/alice/a/a.koplugin-v1.zip"
    assert not list((tmp_path / "alice" / "a").glob("*.tmp"))
    s.remove("alice/a", pkg.filename)
    assert not s.path_for("alice/a", pkg.filename).exists()
