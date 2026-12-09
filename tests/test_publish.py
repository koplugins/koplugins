from kop.publish import publish
from tests.content_helpers import EN_DOC, write_doc
from tests.helpers import FakeGit


def test_publish_refuses_invalid_docs(tmp_settings):
    write_doc(tmp_settings.content_dir, "plugin", "alice/simpleui", "en", EN_DOC | {"approved": True, "title": "short"})
    git = FakeGit()
    assert publish(tmp_settings, "content: batch", git) and git.committed == []


def test_publish_commits_valid_content(tmp_settings):
    write_doc(tmp_settings.content_dir, "plugin", "alice/simpleui", "en", EN_DOC | {"approved": True})
    git = FakeGit()
    assert publish(tmp_settings, "content: batch", git) == [] and git.committed == [["content"]] and git.pulled
