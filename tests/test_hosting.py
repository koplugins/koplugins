from kop.hosting import HostingRules
from tests.helpers import make_plugin


def test_hosting_modes(tmp_path):
    r = HostingRules.load(tmp_path / "h.json")
    assert r.mode(make_plugin(stars=12)) == "prepared" and r.mode(make_plugin(stars=3)) == "on_demand"
    r.opt_out("alice/simpleui")
    assert r.mode(make_plugin()) == "github"
    r.pin("alice/simpleui", "v0.9")
    assert r.served_version(make_plugin()) == "v0.9"
    r.save()
    assert HostingRules.load(tmp_path / "h.json").mode(make_plugin()) == "github"


def test_hidden_and_license_forbids(tmp_path):
    r = HostingRules.load(tmp_path / "h.json")
    r.hide("alice/simpleui")
    assert r.mode(make_plugin()) == "hidden"
    r.unhide("alice/simpleui")
    r.data["license_forbids"].append("alice/simpleui")
    assert r.mode(make_plugin()) == "github"


def test_resume_and_unpin(tmp_path):
    r = HostingRules.load(tmp_path / "h.json")
    r.opt_out("alice/simpleui"); r.resume("alice/simpleui")
    r.pin("alice/simpleui", "v0.9"); r.unpin("alice/simpleui")
    assert r.mode(make_plugin()) == "prepared" and r.served_version(make_plugin()) == "v1.0"


def test_hosting_command_updates_file_and_commits(tmp_settings):
    from kop.hosting import run_hosting
    from tests.helpers import FakeGit

    git = FakeGit()
    assert run_hosting(tmp_settings, "stop", "alice/simpleui", None, git) == 0
    assert HostingRules.load(tmp_settings.data_dir / "hosting.json").mode(make_plugin()) == "github"
    assert git.committed == [["data/hosting.json"]]


def test_pin_refuses_unbuilt_version(tmp_settings):
    from kop.hosting import run_hosting
    from tests.helpers import FakeGit

    git = FakeGit()
    assert run_hosting(tmp_settings, "pin", "alice/simpleui", "v0.1", git) == 1 and git.committed == []


def test_stop_and_hide_delete_hosted_files(tmp_settings):
    from kop.db import DB
    from kop.hosting import run_hosting
    from kop.packaging import Package
    from kop.store import FileStore
    from tests.helpers import FakeGit

    db, store = DB(tmp_settings.db_path), FileStore(tmp_settings.files_dir)
    for pid, v in (("alice/simpleui", "v1.0"), ("alice/other", "v2")):
        pkg = Package(f"x-{v}.zip", "x.koplugin", b"zip", "a" * 64, 3)
        store.save(pid, pkg)
        db.add_build(pid, v, pkg, "2026-12-09T00:00:00+00:00")
    run_hosting(tmp_settings, "stop", "alice/simpleui", None, FakeGit())
    run_hosting(tmp_settings, "hide", "alice/other", None, FakeGit())
    assert db.all_builds() == {} and not list(tmp_settings.files_dir.rglob("*.zip"))
