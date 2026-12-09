import subprocess

from kop.gitops import Git


def sh(*args, cwd):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


def make_clone(tmp_path):
    remote = tmp_path / "remote.git"
    sh("git", "init", "-q", "--bare", "-b", "main", str(remote), cwd=tmp_path)
    work = tmp_path / "work"
    sh("git", "clone", "-q", str(remote), str(work), cwd=tmp_path)
    for k, v in (("user.name", "t"), ("user.email", "t@example.test")):
        sh("git", "config", k, v, cwd=work)
    (work / "data").mkdir()
    (work / "data" / "catalog.json").write_text("{}\n")
    sh("git", "add", ".", cwd=work)
    sh("git", "commit", "-q", "-m", "init", cwd=work)
    sh("git", "push", "-q", "origin", "main", cwd=work)
    return work


def test_pull_works_with_a_dirty_tracked_file(tmp_path):
    work = make_clone(tmp_path)
    (work / "data" / "catalog.json").write_text('{"refreshed": true}\n')
    Git(work).pull()
    assert (work / "data" / "catalog.json").read_text() == '{"refreshed": true}\n'


def test_commit_and_push_reaches_the_remote(tmp_path):
    work = make_clone(tmp_path)
    (work / "data" / "catalog.json").write_text('{"v": 2}\n')
    Git(work).commit_and_push(["data/catalog.json"], "data: test")
    log = subprocess.run(["git", "log", "--oneline", "origin/main"], cwd=work, capture_output=True, text=True).stdout
    assert "data: test" in log
