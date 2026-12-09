from kop.ids import IdRegistry
from tests.helpers import make_repo


def test_ids_stable_and_renames_redirect(tmp_path):
    reg = IdRegistry(tmp_path / "ids.json")
    assert reg.id_for(make_repo(node_id="R1", owner="Alice", name="simpleui.koplugin")) == "alice/simpleui"
    assert reg.id_for(make_repo(node_id="R1", owner="alice", name="simple-ui")) == "alice/simple-ui"
    assert reg.old_ids() == {"alice/simpleui": "alice/simple-ui"}


def test_ids_collision_gets_suffix(tmp_path):
    reg = IdRegistry(tmp_path / "ids.json")
    a = reg.id_for(make_repo(node_id="R1", name="foo"))
    b = reg.id_for(make_repo(node_id="R2", name="foo.koplugin"))
    assert (a, b) == ("alice/foo", "alice/foo-2")


def test_ids_persist(tmp_path):
    reg = IdRegistry(tmp_path / "ids.json")
    reg.id_for(make_repo(node_id="R1"))
    reg.save()
    assert IdRegistry(tmp_path / "ids.json").id_for(make_repo(node_id="R1", name="renamed")) == "alice/renamed"
    assert IdRegistry(tmp_path / "ids.json").old_ids() == {}
