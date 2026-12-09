import gzip
from datetime import timedelta

from kop.backup import KEEP_BACKUPS, backup
from kop.db import DB
from tests.helpers import NOW


def test_backup_is_restorable_and_pruned(tmp_settings):
    DB(tmp_settings.db_path).upsert_user("google", "s1")
    for d in range(16):
        path = backup(tmp_settings, NOW + timedelta(days=d), run=lambda *a, **k: None)
    assert len(list(tmp_settings.backups_dir.glob("*.sqlite.gz"))) == KEEP_BACKUPS == 14
    restored = tmp_settings.var_dir / "r.sqlite"
    restored.write_bytes(gzip.decompress(path.read_bytes()))
    assert DB(str(restored)).upsert_user("google", "s1") == (1, False)


def test_backup_copies_off_server_when_remote_set(tmp_settings):
    calls = []
    tmp_settings.backup_remote = "b2:koplugins-backups"
    path = backup(tmp_settings, NOW, run=lambda cmd, **k: calls.append(cmd))
    assert calls == [["rclone", "copy", str(path), "b2:koplugins-backups"],
                     ["rclone", "delete", "--min-age", "15d", "b2:koplugins-backups"]]
