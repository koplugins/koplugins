"""The weekly session: what to write next, and notices for authors whose plugins have no license."""

from __future__ import annotations

from kop.content import Content
from kop.hosting import HostingRules
from kop.i18n import SITE
from kop.models import Plugin

NOTICE = """Hi! koplugins.com is an unofficial community directory of KOReader plugins, and it lists {name}:
{url}

Readers can download {name} there as a ready-to-install zip: the `{folder}` folder, unchanged, packaged from your latest version on GitHub, so it unzips straight into `koreader/plugins`. Your repository is linked and credited on the page.

The repository doesn't have a license yet. If you'd rather we didn't host a copy, just reply here or email contact@koplugins.com and we'll switch the download to point to your GitHub release instead, right away.

If you're happy for others to share it, adding a license file (for example MIT or GPL-3.0, like many KOReader plugins) would make that clear for everyone.

Thanks for making {name}!
"""


def next_queue(plugins: list[Plugin], content: Content, readme_shas: dict[str, str], n: int) -> list[str]:
    listed = sorted((p for p in plugins if p.level == "listed"), key=lambda p: (not p.featured, -p.details.stars, p.id))
    new = [p.id for p in listed if (content.plugin(p.id, "en") or {}).get("approved") is not True]
    changed = [p.id for p in listed
               if (content.plugin(p.id, "en") or {}).get("approved") is True
               and p.id in readme_shas and readme_shas[p.id] != (content.plugin(p.id, "en") or {}).get("readme_sha")]
    return (new + changed)[:n]


def draft_notices(plugins: list[Plugin], rules: HostingRules, sent: set[str], n: int) -> dict[str, str]:
    wanted = sorted((p for p in plugins if p.level == "listed" and p.details.license is None
                     and rules.mode(p) in ("prepared", "on_demand") and p.id not in sent),
                    key=lambda p: (not p.featured, -p.details.stars, p.id))
    return {p.id: NOTICE.format(name=p.name, url=SITE + p.path(), folder=p.folder) for p in wanted[:n]}
