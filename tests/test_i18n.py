from kop.i18n import HREFLANG, HTML_LANG, KEY_PAGES, LANGS, TEXT_LIMITS, strings, url


def test_string_files_have_same_keys():
    assert strings("en").keys() == strings("ja").keys() == strings("zh-tw").keys()
    assert strings("en")["unofficial"] == "Unofficial community directory, not affiliated with the KOReader project."
    assert strings("en")["credit"] == "Discovery rule adapted from appstore.koplugin by omer-faruq."


def test_required_keys_and_placeholders():
    for lang in LANGS:
        t = strings(lang)
        for key in ("unofficial", "credit", "translated_from_english", "no_longer_maintained", "download",
                    "tab_overview", "tab_changes", "tab_reviews", "provenance", "readme_heading", "read_on_github",
                    "sign_in_google", "consent_text", "consent_accept", "consent_decline", "lang_name"):
            assert t[key], (lang, key)
        for device in ("kobo", "kindle", "pocketbook", "android"):
            assert "{folder}" in t[f"install_{device}"], (lang, device)
        assert all(p in t["provenance"] for p in ("{version}", "{date}", "{sha}"))


def test_taiwan_vocabulary():
    text = " ".join(str(v) for v in strings("zh-tw").values())
    assert "外掛" in text and "下載" in text and "插件" not in text and "下载" not in text


def test_urls_and_codes():
    assert url("en", "/") == "https://koplugins.com/" and url("ja", "/") == "https://koplugins.com/ja/"
    assert url("zh-tw", "/plugin/a/b") == "https://koplugins.com/zh-tw/plugin/a/b"
    assert HTML_LANG["zh-tw"] == "zh-Hant-TW" and HREFLANG["zh-tw"] == "zh-TW"
    assert KEY_PAGES == ["home", "install", "about"] and TEXT_LIMITS["ja"]["title"] == (15, 32)
