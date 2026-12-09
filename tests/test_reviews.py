import pytest

from tests.conftest import AuthClient
from tests.helpers import make_plugin, seed_catalog

ORIGIN = {"Origin": "https://koplugins.com"}


class ReviewClients:
    def __init__(self, settings):
        self.settings = settings
        seed_catalog(settings, [make_plugin()])

    def anonymous(self):
        return AuthClient(self.settings)

    def signed_in(self, sub="sub-1"):
        c = AuthClient(self.settings, sub=sub)
        c.sign_in()
        return c


@pytest.fixture
def review_client(tmp_settings):
    return ReviewClients(tmp_settings)


def put(c, **body):
    return c.put("/api/v1/plugin/alice/simpleui/review", json={"stars": 5, "text": "", "lang": "en", **body}, headers=ORIGIN)


def test_review_needs_sign_in(review_client):
    assert put(review_client.anonymous()).status_code == 401


def test_review_needs_our_origin(review_client):
    c = review_client.signed_in()
    r = c.put("/api/v1/plugin/alice/simpleui/review", json={"stars": 5, "text": "", "lang": "en"},
              headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_one_review_editable_version_tagged(review_client):
    c = review_client.signed_in()
    assert put(c, stars=4, text="ok").status_code == 200
    put(c, stars=5, text="better")
    body = c.get("/api/v1/plugin/alice/simpleui/reviews?lang=en").json()
    assert body["rating"] == {"avg": 5.0, "count": 1, "dist": [0, 0, 0, 0, 1]}
    assert len(body["reviews"]) == 1 and body["reviews"][0]["version"] == "v1.0"
    assert body["mine"]["text"] == "better" and body["reviews"][0]["display_name"].startswith("Reader ")


def test_delete_own_review(review_client):
    c = review_client.signed_in()
    put(c)
    assert c.delete("/api/v1/plugin/alice/simpleui/review", headers=ORIGIN).status_code == 200
    assert c.get("/api/v1/plugin/alice/simpleui/reviews").json()["reviews"] == []


@pytest.mark.parametrize("bad", [{"stars": 0}, {"stars": 6}, {"text": "x" * 2001}, {"text": "visit example.com"},
                                 {"text": "see https://x.y"}, {"lang": "zh-cn"}])
def test_invalid_reviews_rejected(review_client, bad):
    assert put(review_client.signed_in(), **bad).status_code == 422


def test_html_is_stored_as_plain_text(review_client):
    c = review_client.signed_in()
    put(c, text="<img src=x onerror=alert(1)>")
    assert c.get("/api/v1/plugin/alice/simpleui/reviews").json()["reviews"][0]["text"] == "<img src=x onerror=alert(1)>"


def test_reader_language_first(review_client):
    put(review_client.signed_in("ja-reader"), lang="ja", text="良い")
    put(review_client.signed_in("en-reader"), lang="en", text="good")
    langs = [r["lang"] for r in review_client.anonymous().get("/api/v1/plugin/alice/simpleui/reviews?lang=ja").json()["reviews"]]
    assert langs == ["ja", "en"]
    body = review_client.anonymous().get("/api/v1/plugin/alice/simpleui/reviews?lang=en").json()
    assert [r["lang"] for r in body["reviews"]] == ["en", "ja"] and body["mine"] is None


def test_only_listed_plugins(review_client):
    c = review_client.signed_in()
    r = c.put("/api/v1/plugin/nobody/nothing/review", json={"stars": 5, "text": "", "lang": "en"}, headers=ORIGIN)
    assert r.status_code == 404
    assert c.get("/api/v1/plugin/nobody/nothing/reviews").status_code == 404


def test_rate_limited(review_client, monkeypatch):
    monkeypatch.setattr("kop.api.reviews.REVIEW_LIMITS", {"account": (1, 3600), "ip": (120, 3600)})
    c = review_client.signed_in()
    assert put(c).status_code == 200
    assert put(c).status_code == 429
