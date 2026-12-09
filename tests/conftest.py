import json

import pytest

from kop.config import Settings


@pytest.fixture
def tmp_settings(tmp_path):
    repo, var = tmp_path / "repo", tmp_path / "var"
    (repo / "data").mkdir(parents=True)
    (repo / "content").mkdir()
    var.mkdir()
    (repo / "data" / "denylist.json").write_text(json.dumps({"repos": ["ZlibraryKO/zlibrary.koplugin"], "domains": []}))
    (repo / "data" / "meta.json").write_text("{}")
    (repo / "data" / "ids.json").write_text("{}")
    return Settings(repo_dir=repo, var_dir=var)


@pytest.fixture
def db(tmp_path):
    from kop.db import DB

    return DB(str(tmp_path / "t.sqlite"))
