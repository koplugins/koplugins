# SEO suggestions — 2026-12-16

Based on Google Search Console data (seen through GA4, last 28 days: Nov 18 – Dec 15, 2026), a Google search for "koplugin", and a read of the live site and this repo.

## Setup state

- **GA4 property:** `koplugins`, property ID **568891809**, web stream "koplugins", Measurement ID **`G-ZWXZ3DWL25`**. This is the ID the site loads, via `<body data-ga-id>` in `kop/site/static/script.js`. Data collection is active.
- **Spare properties** 570228861 and 570235617 (one had the empty stream `G-58NMG7WBWR`) are to be moved to trash. They are deleted for good 35 days after that.
- **Search Console:** the Domain property `koplugins.com` is linked to the GA4 stream above. The Search Console reports (Queries, Google organic search traffic, Generative AI) are published in GA under Reports.
- **Tracking gap:** visitors who send Do Not Track or Global Privacy Control are not counted (see `script.js`). Test in plain Chrome, not Brave or a browser with a privacy extension.

## Baseline (28 days to Dec 15, 2026)

| Query | Clicks | Impressions | CTR | Avg position |
|---|---:|---:|---:|---:|
| **Total** | 30 | 1,306 | 2.3% | 7.55 |
| koreader plugins | 9 | 244 | 3.7% | 6.95 |
| koplugins | 3 | 6 | 50% | 1.67 |
| koplugin | 2 | 7 | 28.6% | 3.00 |
| koreader | 2 | 16 | 12.5% | 9.50 |
| koreader plugin | 2 | 27 | 7.4% | 6.41 |
| ai dictionary koreader | 1 | 2 | 50% | 6.00 |
| best koreader plugins | 1 | 17 | 5.9% | 9.65 |
| bookshelf koreader | 1 | 141 | 0.7% | 7.18 |

- Google clicks started around Dec 11–12.
- Search Console's last 1–2 days are always incomplete, so ignore the drop on the last day until it fills in.
- GA hides rare queries, so the clicks in the query table can come out lower than in the clicks chart. For exact numbers, use Search Console → Performance → Search results.

## Owner decisions (2026-12-16)

After a look at the Dec 9 design (`docs/superpowers/specs/2026-12-09-koplugins-rebuild-design.md`):

- **Keep:** pages stay out of Google until they have an approved text (no thin pages), and no page is ever removed. Translations must match the current English text. The writing queue stays stars-first.
- **Keep the fork rule** (owner: no redundant plugins). This holds even though some big plugins are forks: Assistant 694★, Storefront 460★, LocalSend 398★, X-Ray 270★ and FileBrowser 174★ (GitHub search, 2026-12-16).
- **Not doing:** suggestions 2 (list forks) and 3 (remove stale plugins). Suggestion 5 (Bookshelf description) waits for more search data.
- **Doing:** suggestion 1, through the weekly text session in §6.9 of the spec (`kop queue`, `kop factsheet`, `kop publish`).
- **Cutoff (owner, 2026-12-16, after batch 3):** write texts only for featured plugins with **20 or more GitHub stars**. That leaves 112 plugins, 5 batches (four of 25, one of 12). The 76 featured plugins with 10–19 stars stay README-only and out of Google for now. Write one of them only if its downloads pick up or someone asks. In the first week (10–16 Dec) the 114 remaining plugins under 30 stars had 52 unique downloads between them.

## Progress

- **2026-12-16, batch 2:** the owner chose to write texts for all 246 featured plugins, in batches of 25, as fast as the fact checks allow. 23 plugins got approved texts in English, Japanese and Traditional Chinese; each language now has 26 indexable plugin pages and 44 URLs in its sitemap (a local build passed `check_site`). Fact sheets are in `drafts/factsheets-2026-12-16.txt`. Deployed to the VPS on 2026-12-16 (`1520ab4`): live sitemaps list 44 URLs per language, and 77 new URLs were sent to IndexNow.
- **Held back (owner, 2026-12-16)**, so skip these in later batches even though `kop queue` keeps listing them:
  - `hesan1232/fanqie`: fakes the Fanqie app's device identity and signatures, decrypts its content, and downloads whole books.
  - `koplugin-swipe-animation/swipe_animation`: a KOReader patch that overwrites KOReader's own files, not a plugin.
  - `kaikozlov/kindle`: its main feature is removing Kindle DRM.
  - `ogkevin/kobo`: has a Kobo Store DRM decryption option. Its draft is kept in `drafts/held/`.
  - `AnkioTomas/moon`: already on the denylist; it shows in the queue only because `catalog.json` is from the Dec 9 crawl.
  - `korcomic/comicreader` (held in batch 3): its release zip ships a replacement `statistics.koplugin` that overwrites KOReader's built-in Statistics plugin.
  - `kaikozlov/acsm` (held in batch 3): its main feature is turning Adobe-DRM library loans into plain EPUB.
  - `brendanlefebvre/supersync` (skipped in batch 5): the author's README says not to use it yet; an AI-written prototype with no release. README-only until the author says it is ready.
  - `norude/tts` (skipped in batch 5): too little to say (tiny README, no release, needs a separate speech server). README-only for now.
  - `itsparassharma/pokepal-for-kindle` (held in batch 6, owner ruling): a fan-made Pokémon pet game whose zip ships Pokémon sprites (Nintendo IP). README-only. Its draft is in the batch 6 scratch folder, not committed.
  - `1231246/kindle-clone-ui` (held in batch 7, owner ruling): its zip bundled Amazon Ember fonts and Kindle-style screensaver images; README ~1 KB. README-only; downloads from GitHub since `7a944cd`.
  - `codep-alt/bookdrop` (held in batch 7, owner ruling): optional Z-Library login and a bundled manga reader with Aidoku-compatible sources. README-only.
  - `ioannde/kindle-yaknigi-client` (held in batch 8, owner ruling): an unofficial Yandex Books client whose `crypt.lua` decrypts Yandex's AES-encrypted books for KOReader (a DRM workaround, like ACSM). README-only; its hosted zip was left as is.
  - `hesan1232/koobone` and `jackchensky/koocomic`: on the denylist and not live (404); `kop queue` still lists them only because `catalog.json` is from the Dec 9 crawl.
- Seven category corrections are in `data/meta.json`. They take effect at the next `kop crawl`.
- **2026-12-16, batch 3:** 25 plugins got approved English texts (owner approved all fact sheets as written); fact sheets are in `drafts/factsheets-2026-12-16-batch3.txt`. Nine more category corrections were added to `data/meta.json`. Translated into Japanese and Traditional Chinese, local build passed `check_site`, deployed on 2026-12-16 (`8171b79`): live sitemaps list 69 URLs per language, and 75 new URLs were sent to IndexNow.
- **2026-12-16, batch 4:** 25 more plugins approved (owner approved all fact sheets as written) and translated; fact sheets in `drafts/factsheets-2026-12-16-batch4.txt`; 14 more category corrections in `data/meta.json`. Local build passed `check_site` with 94 URLs per language.
- **Skipped in batch 4, ruled OK by the owner (2026-12-16), written in batch 5:**
  - `gytwo/quickui`: one built-in quick action launches a Z-Library plugin if installed; the owner keeps it listed (like InkSurf). Its text does not mention that action. The same applies to `renandeivison/quicksettings` (batch 5).
  - `kbarni/kinamp`: our hosted zip held only the Lua plugin folder, without the native player. Switched to GitHub downloads on 2026-12-16 (`cb4f501`: `opted_out` in `data/hosting.json`, our zip removed on the server, Cloudflare purge); its text explains the full install.
  - `artemartemenko/koreader_multiuser`: needs a user patch (`1-multiuser.lua`) besides the plugin folder. Switched to GitHub downloads with KinAMP.
- **2026-12-16, batch 5:** 25 plugins approved (owner approved all fact sheets as written); fact sheets in `drafts/factsheets-2026-12-16-batch5.txt`; 11 more category corrections in `data/meta.json`. Translated; local build passed `check_site` with 119 URLs per language. Deployed on 2026-12-16 (`997902d`): live sitemaps list 119 URLs per language; 75 new URLs sent to IndexNow. About 60 plugins at 20+ stars remain: 3 batches (25, 25, 10).
- **2026-12-16, batch 6:** 24 plugins approved (owner approved all fact sheets as written) and translated; local build passed `check_site` with 143 URLs per language; deployed on 2026-12-16 (`8d021dd`): live sitemaps list 143 URLs per language, 72 new URLs sent to IndexNow; fact sheets in `drafts/factsheets-2026-12-16-batch6.txt`; 13 more category corrections in `data/meta.json`. PokePal held; KOOBONE and KooComic skipped (denylisted), so 33 remain at 20+ stars: batches 7 (25) and 8 (8).
- **2026-12-16, hosting:** Kindle Clone UI, Page Notes (bundled third-party stickers) and PokePal switched to GitHub downloads (`7a944cd`: `opted_out`, our zips removed on the server, Cloudflare purge). Known issue: PokePal's redirect goes to its KUAL package, because the Dec 9 catalog lists only that asset; fix by preferring a `koreader`-named asset in `kop/github.py` or at the next crawl.
- **2026-12-16, batch 7:** 23 plugins approved (owner approved all fact sheets as written) and translated; fact sheets in `drafts/factsheets-2026-12-16-batch7.txt`; 12 more category corrections in `data/meta.json`; local build passed `check_site` with 166 URLs per language. Deployed on 2026-12-16 (`e84312d`): live sitemaps list 166 URLs per language, 69 new URLs sent to IndexNow. 8 plugins at 20+ stars remain (batch 8).
- **2026-12-16, batch 8 (last):** 7 plugins approved (owner approved all fact sheets as written) and translated; fact sheets in `drafts/factsheets-2026-12-16-batch8.txt`; 4 more category corrections in `data/meta.json`; local build passed `check_site` with 173 URLs per language. Deployed on 2026-12-16 (`cfd49ff`): live sitemaps list 173 URLs per language, 21 new URLs sent to IndexNow. **The 20+ star cutoff is now complete:** every featured plugin with 20 or more stars has an approved text or is on the held/denylisted list above.
- **Not yet done:** 48 featured plugins have no prepared zip on the server (probably GitHub's unauthenticated rate limit during the single launch `kop releases` run); their first download builds one on demand. Building them ahead of time is optional.

- **2026-12-17, suggestion 6 (best plugins page), owner-approved:** built as a Guides section instead of a stars ranking. Research (top Google result for "best koreader plugins" is an editorial listicle; MobileRead newcomers ask what is essential and what is built in) showed searchers want curated picks with reasons. New: `/guides` hub (groups "Best plugins for…" and "How to…"), the article `/guides/best-koreader-plugins-for-new-users` (picks by need with plugin cards placed by `[[plugins: …]]` markers), a home-page line for new users, "Featured in" links on plugin pages, and "Guides" in the top menu. Guide docs are page docs with `"guide": true`, a `date` and a `kind` (picks/howto). Ideas for next guides: best plugins for Kindle, for manga and comics, sleep screens, AI; how to send highlights to Obsidian or Readwise.

- **2026-12-17, suggestion 4 (backlinks):** the owner sent the link outreach from `drafts/outreach-2026-12-17.md` (blog pitches to The eBook Reader and Good e-Reader, AppStore GitHub issue, r/koreader, MobileRead wiki and the "Essential Plugins?" thread, Show HN, Spanish forum). The owner's own 2026-12-10 MobileRead thread was left as it is. Piracy directories (FMHY, NetMegathread) are not targets. Follow up: answer replies; one polite follow-up to the blogs after about a week; check Ahrefs Backlinks → New weekly; compare "koreader plugins" (position 6.95 on Dec 15) in Search Console in 2–3 weeks.

- **2026-12-17, Search Console:** no sitemap had ever been submitted; the owner submitted `https://koplugins.com/sitemap.xml` (index of the three language sitemaps, 175 URLs each). It showed "Couldn't fetch" right after submitting, but the files return 200 `text/xml`, are valid XML, and URL inspection already lists the sitemap under Discovery. Pages report (data from about Dec 12): 7 indexed, 861 not indexed — 812 noindex (intended, includes plugin pages that got texts after that crawl), 43 "Crawled – currently not indexed" (e.g. /plugins, /ja/install, /ja/category/sync; crawled Dec 12 when the site was mostly noindex), 3 redirects, 2 canonical alternates, 1 robots.txt (download/API). Requested indexing for /, /guides, /guides/best-koreader-plugins-for-new-users, /plugins, /ja/, /zh-tw/. Check again around Dec 24: sitemap Success, Indexed rising toward 525.

## Suggestions, most important first

### 1. Write and approve texts for more plugins (the biggest lever)

Only **3 of about 525 plugin pages** can be indexed by Google: AppStore, SimpleUI and Bookshelf. This is not a sitemap bug. `kop/site/build.py` marks a plugin page `noindex` when it has no approved text (`"noindex": doc is None`), and `kop/content.py:indexable()` needs `"approved": true` in `content/plugins/<owner>/<name>/en.json`. Translations also need a `source_sha` that matches the English text. The sitemap then lists only the indexable pages, so it is right as it is. Do **not** add `noindex` pages to it.

Each approved text adds the page, in each language, to the sitemap automatically. Write the next texts in order of search demand, stars and downloads. The AI and dictionary plugins already get searches ("ai dictionary koreader").

### 2. List popular forks

`kop/levels.py` → `classify()` starts with `if d.is_fork ... return "ignored"`. So `omer-faruq/assistant.koplugin` gets no page. It has **694 stars**, was updated on 2026-11-23, and has the topic `koreader-plugin`. On GitHub it is a fork of `drewbaumann/AskGPT`. It also ranks #3 on Google for "koplugin".

Suggested rule: list a fork when it is clearly its own project. For example, the fork has more stars than its parent, or at least 50 stars and recent pushes. Other popular plugins are probably missing for the same reason.

### 3. Remove stale plugins from the listing

`classify()` keeps any plugin that was listed once listed forever (`was_listed`). It only loses the "maintained" flag. For example, `dourofficer/assistant` has 4 stars and its last push was 2025-12-10, more than a year ago. Yet it is listed in the AI category while the 694-star Assistant is not. Consider dropping old, low-star plugins from the listing, or at least sorting them below maintained ones.

### 4. Push "koreader plugins" into the top 3

It is the main keyword: 244 impressions at position 7.0. The homepage title already starts with it ("KOReader plugins: download, install and review"). Clicks rise sharply from position 7 to the top 3. Ways to get there:
- More indexable plugin pages (point 1) that link back to the homepage and the category pages.
- Backlinks from KOReader places: the MobileRead forum, r/koreader, and plugin GitHub READMEs.
- Ask the AppStore author (`omer-faruq/appstore.koplugin`, 719 stars) to link to `/plugin/omer-faruq/appstore` from the README.

### 5. Improve the Bookshelf result's CTR

"bookshelf koreader" gets 141 impressions at position 7.2, but only a 0.7% CTR. About 2–3% is normal at that position. The title is already good ("Bookshelf KOReader Plugin: Browse Your Library on a Shelf"). Searchers probably want the GitHub repo or the Reddit thread, which rank above. Use the meta description to show what GitHub doesn't: the ready-to-install zip download, install steps in plain words, and screenshots if the page has them. Add the same to the page itself.

### 6. Add a "best KOReader plugins" page

"best koreader plugins" is at position 9.7 with no dedicated page. A page like `/best-koreader-plugins` that ranks the top 10–15 plugins by stars, downloads and reviews would match this search directly. It would also support "koreader plugins".

### 7. Ignore "koplugin" as a brand problem

Every KOReader plugin folder ends in `.koplugin`, so "koplugin" is a generic technical word, not the brand. GitHub repos named `*.koplugin` will always rank above. Position 3 is fine. The real brand query, "koplugins", is at 1.7.

## Check again

- **Dec 17–18:** see whether the Dec 15 dip filled in.
- **After the next batch of approved texts:** in Search Console → Pages, check that the new plugin URLs show as indexed. Compare clicks and positions with the baseline above.
