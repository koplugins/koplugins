"""Runs the real kop/site/static/script.js under Node with a small fake page, to check what it sends to Google Analytics."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "kop" / "site" / "static" / "script.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js to run script.js")

# A page with GA switched on (data-ga-id on <body>) and one link; the harness clicks a <span> inside the link,
# like a visitor clicking the button text, then prints everything gtag() pushed to window.dataLayer.
HARNESS = r"""
const fs = require("fs"), vm = require("vm");
const [scriptPath, href] = process.argv.slice(1);
const listeners = {};
function node(tag, attrs, parent) {
  return {
    nodeName: tag.toUpperCase(), parentNode: parent || null, attrs: Object.assign({}, attrs),
    getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
    setAttribute(k, v) { this.attrs[k] = String(v); },
    appendChild(c) { return c; },
    addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
  };
}
const html = node("html");
const body = node("body", { "data-ga-id": "G-TEST" }, html);
const document = Object.assign(node("#document"), {
  body, head: node("head", {}, html), documentElement: html,
  getElementById() { return null; }, querySelector() { return null; }, querySelectorAll() { return []; },
  createElement(tag) { return node(tag); }, createTextNode(t) { return { nodeName: "#text", textContent: t }; },
});
html.parentNode = document;
const link = node("a", { href }, body);
link.href = "https://koplugins.com" + href;
const span = node("span", {}, link);

const page = { document, navigator: {}, location: { hash: "", origin: "https://koplugins.com" }, console,
               fetch: () => new Promise(() => {}) };
page.window = page;
vm.runInNewContext(fs.readFileSync(scriptPath, "utf8"), page);
(listeners.click || []).forEach((fn) => fn({ type: "click", target: span, preventDefault() {} }));
console.log(JSON.stringify((page.dataLayer || []).map((args) => Array.from(args))));
"""


def ga_events_after_clicking(href: str) -> list:
    run = subprocess.run(["node", "-e", HARNESS, str(SCRIPT), href], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    return [args for args in json.loads(run.stdout) if args[0] == "event"]


def test_clicking_a_download_link_sends_a_download_event_to_ga():
    assert ga_events_after_clicking("/download/andyhazz/bookshelf/v6.8.0") == [
        ["event", "download", {"plugin_id": "andyhazz/bookshelf",
                               "link_url": "https://koplugins.com/download/andyhazz/bookshelf/v6.8.0"}],
    ]


def test_clicking_any_other_link_sends_no_event():
    assert ga_events_after_clicking("/plugin/andyhazz/bookshelf") == []
