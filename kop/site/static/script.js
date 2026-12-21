/* koplugins page script: tabs, README/changes loaders, reviews, browse filters, analytics. No dependencies. */
(function () {
  "use strict";

  var I = {};
  try { I = JSON.parse(document.getElementById("kop-i18n").textContent); } catch (e) { I = {}; }
  var LANG = document.body.getAttribute("data-lang") || "en";

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined && text !== null) e.textContent = String(text);  // never innerHTML for user text
    return e;
  }
  function api(method, url, body) {
    var opts = { method: method, headers: {}, credentials: "same-origin" };
    if (body !== undefined) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
    return fetch(url, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        if (!r.ok) {
          var err = new Error(typeof data.detail === "string" ? data.detail : ("HTTP " + r.status));
          err.status = r.status;
          throw err;
        }
        return data;
      });
    });
  }
  function fmt(s, vars) { return String(s || "").replace(/\{(\w+)\}/g, function (_, k) { return vars[k]; }); }
  function stars(n) { var s = ""; for (var i = 1; i <= 5; i++) s += i <= n ? "★" : "☆"; return s; }

  /* ---------- Analytics (Google Analytics, Ahrefs Web Analytics) ---------- */
  // Disclosed on the Privacy page. Visitors who send Do Not Track or Global Privacy Control are not counted.
  function loadGA(id) {
    var s = el("script", { async: "", src: "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(id) });
    document.head.appendChild(s);
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag("js", new Date());
    window.gtag("config", id, { anonymize_ip: true });
    // Downloads go through /download/<owner>/<name>/<version> on our own domain with no .zip at the end, so GA's
    // automatic file_download never sees them. Sending our own event lets a "download" key event mark the visit engaged.
    document.addEventListener("click", function (ev) {
      for (var a = ev.target; a && a.getAttribute; a = a.parentNode) {
        var m = a.nodeName === "A" && /^\/download\/([^\/]+\/[^\/]+)\//.exec(a.getAttribute("href") || "");
        if (m) return window.gtag("event", "download", { plugin_id: m[1], link_url: a.href });
      }
    });
  }
  function loadAhrefs(key) {
    // Same tag Ahrefs gives: <script src="https://analytics.ahrefs.com/analytics.js" data-key="..." async>
    document.head.appendChild(el("script", { async: "", src: "https://analytics.ahrefs.com/analytics.js", "data-key": key }));
  }
  (function analytics() {
    if (navigator.doNotTrack === "1" || window.doNotTrack === "1" || navigator.globalPrivacyControl === true) return;
    var ga = document.body.getAttribute("data-ga-id");
    var ahrefs = document.body.getAttribute("data-ahrefs-key");
    if (ga) loadGA(ga);
    if (ahrefs) loadAhrefs(ahrefs);
  })();

  /* ---------- plugin page ---------- */
  function initPlugin(root) {
    var id = root.getAttribute("data-plugin");
    var base = "/api/v1/plugin/" + id;
    var loaded = {};

    var tabs = $("[data-default-tab]", root);
    var first = (tabs && tabs.getAttribute("data-default-tab")) || "intro";

    function show(tab) {
      if (["reviews", "intro", "versions"].indexOf(tab) < 0) tab = first;
      $$("[data-panel]", root).forEach(function (p) { p.hidden = p.getAttribute("data-panel") !== tab; });
      $$("[data-tab]", root).forEach(function (a) {
        a.setAttribute("aria-selected", a.getAttribute("data-tab") === tab ? "true" : "false");
      });
      if (tab === "versions" && !loaded.changes) { loaded.changes = true; loadChanges(); }
      if (tab === "reviews" && !loaded.reviews) { loaded.reviews = true; loadReviews(); }
    }
    window.addEventListener("hashchange", function () { show(location.hash.slice(1)); });
    show(location.hash.slice(1));

    var readme = $("[data-readme]", root);
    if (readme) {
      readme.appendChild(el("p", { "class": "muted" }, I.readme_loading));
      api("GET", base + "/readme").then(function (data) {
        readme.innerHTML = data.html || "";  // sanitized on the server (nh3)
      }).catch(function () {
        readme.textContent = "";
        readme.appendChild(el("a", { href: readme.getAttribute("data-github"), rel: "noopener" }, I.read_on_github));
      });
    }

    function loadChanges() {
      var box = $("[data-changes]", root);
      box.appendChild(el("p", { "class": "muted" }, I.changes_loading));
      api("GET", base + "/changes").then(function (data) {
        box.textContent = "";
        if (!data.releases || !data.releases.length) { box.appendChild(el("p", {}, I.changes_none)); return; }
        data.releases.forEach(function (r) {
          var item = el("section", { "class": "release" });
          item.appendChild(el("h3", {}, r.tag + " · " + r.date));
          var body = el("div", { "class": "release-notes" });
          body.innerHTML = r.html;  // sanitized on the server (nh3)
          item.appendChild(body);
          box.appendChild(item);
        });
      }).catch(function () {
        box.textContent = "";
        box.appendChild(el("a", { href: readme ? readme.getAttribute("data-github") + "/releases" : "#", rel: "noopener" }, I.read_on_github));
      });
    }

    function loadReviews() {
      var box = $("[data-reviews]", root);
      Promise.all([api("GET", "/api/v1/me"), api("GET", base + "/reviews?lang=" + encodeURIComponent(LANG))])
        .then(function (res) { renderReviews(box, res[0], res[1]); })
        .catch(function () { box.textContent = I.review_error; });
    }

    function renderReviews(box, me, data) {
      box.textContent = "";
      if (data.rating.count) {
        var summary = el("div", { "class": "rating-summary" });
        summary.appendChild(el("p", { "class": "big-stars" }, "★" + data.rating.avg + " · " + fmt(I.reviews_count, { n: data.rating.count })));
        var bars = el("ul", { "class": "bars" });
        for (var s = 5; s >= 1; s--) {
          var n = data.rating.dist[s - 1];
          var li = el("li", {}, s + "★ ");
          var bar = el("span", { "class": "bar" });
          bar.style.width = Math.round((n / data.rating.count) * 100) + "%";
          li.appendChild(bar);
          li.appendChild(el("span", { "class": "count" }, " " + n));
          bars.appendChild(li);
        }
        summary.appendChild(bars);
        box.appendChild(summary);
      }
      box.appendChild(reviewForm(me, data.mine));
      if (!data.reviews.length) { box.appendChild(el("p", {}, I.reviews_none)); return; }
      var list = el("ul", { "class": "review-list" });
      data.reviews.forEach(function (r) {
        var li = el("li", { "class": "review", lang: r.lang === "zh-tw" ? "zh-Hant-TW" : r.lang });
        var head = el("p", { "class": "review-head" });
        head.appendChild(el("span", { "class": "stars" }, stars(r.stars)));
        head.appendChild(el("strong", {}, " " + r.display_name));
        head.appendChild(el("span", { "class": "muted" }, " · " + new Date(r.updated_at * 1000).toISOString().slice(0, 10) + " · " + r.version));
        li.appendChild(head);
        if (r.text) li.appendChild(el("p", { "class": "review-text" }, r.text));
        if (r.reply) {
          var reply = el("div", { "class": "owner-reply" });
          reply.appendChild(el("strong", {}, I.review_owner_reply));
          reply.appendChild(el("p", {}, r.reply.text));
          li.appendChild(reply);
        }
        list.appendChild(li);
      });
      box.appendChild(list);
    }

    function reviewForm(me, mine) {
      var wrap = el("div", { "class": "review-form" });
      if (!me.signed_in) {
        wrap.appendChild(el("p", { "class": "review-prompt" }, I.review_prompt));
        var google = (me.providers || []).filter(function (p) { return p.key === "google"; }).length;
        var key = google ? "google" : ((me.providers || [])[0] || {}).key;
        if (key) {
          var back = location.origin + location.pathname + "#reviews";
          wrap.appendChild(el("a", { "class": "btn", href: "/api/v1/auth/login/" + key + "?return_to=" + encodeURIComponent(back) }, I.sign_in_google));
        }
        return wrap;
      }
      var form = el("form", {});
      form.appendChild(el("h3", {}, mine ? I.review_edit : I.review_write));
      var fs = el("fieldset", { "class": "star-input" });
      fs.appendChild(el("legend", {}, I.review_your_rating));
      for (var i = 1; i <= 5; i++) {
        var label = el("label", {});
        var radio = el("input", { type: "radio", name: "stars", value: String(i), required: "" });
        if (mine && mine.stars === i) radio.checked = true;
        label.appendChild(radio);
        label.appendChild(document.createTextNode(" " + i + "★ "));
        fs.appendChild(label);
      }
      form.appendChild(fs);
      var text = el("textarea", { name: "text", maxlength: "2000", rows: "4", placeholder: I.review_placeholder });
      text.value = mine ? mine.text : "";
      form.appendChild(text);
      var nameLabel = el("label", { "class": "name-label" }, I.review_display_name + " ");
      var name = el("input", { type: "text", name: "display_name", minlength: "2", maxlength: "40", required: "" });
      name.value = me.display_name || "";
      nameLabel.appendChild(name);
      form.appendChild(nameLabel);
      var msg = el("p", { "class": "form-msg", role: "status" });
      form.appendChild(el("button", { type: "submit", "class": "btn" }, I.review_submit));
      if (mine) {
        var del = el("button", { type: "button", "class": "link" }, I.review_delete);
        del.addEventListener("click", function () {
          api("DELETE", base + "/review").then(function () { loaded.reviews = false; show("reviews"); })
            .catch(function () { msg.textContent = I.review_error; });
        });
        form.appendChild(del);
      }
      form.appendChild(msg);
      form.addEventListener("submit", function (ev) {
        ev.preventDefault();
        var picked = $("input[name=stars]:checked", form);
        if (!picked) return;
        var newName = name.value.trim();
        var step = newName && newName !== me.display_name ? api("PUT", "/api/v1/me", { display_name: newName }) : Promise.resolve();
        step.then(function () {
          return api("PUT", base + "/review", { stars: Number(picked.value), text: text.value, lang: LANG });
        }).then(function () { loaded.reviews = false; show("reviews"); })
          .catch(function (e) { msg.textContent = (e && e.message && e.status === 422) ? e.message : I.review_error; });
      });
      wrap.appendChild(form);
      var account = el("p", { "class": "account" });
      var out = el("button", { type: "button", "class": "link" }, I.sign_out);
      out.addEventListener("click", function () { api("POST", "/api/v1/auth/logout").then(function () { location.reload(); }); });
      var gone = el("button", { type: "button", "class": "link danger" }, I.review_delete_account);
      gone.addEventListener("click", function () {
        if (window.confirm(I.review_delete_account + "?")) api("DELETE", "/api/v1/me").then(function () { location.reload(); });
      });
      account.appendChild(out);
      account.appendChild(document.createTextNode(" · "));
      account.appendChild(gone);
      wrap.appendChild(account);
      return wrap;
    }
  }

  /* ---------- browse page ---------- */
  function initBrowse(list) {
    var rows = $$(".plugin-row", list);
    var q = $("[data-filter-q]");
    var cat = $("[data-filter-category]");
    var sort = $("[data-sort]");
    var none = $("[data-no-results]");
    var known = $("[data-known]");
    var knownData = null;
    var params = new URLSearchParams(location.search);
    q.value = params.get("q") || "";
    if (params.get("category")) cat.value = params.get("category");
    if (params.get("sort")) sort.value = params.get("sort");

    function apply() {
      var term = q.value.trim().toLowerCase();
      var c = cat.value;
      var key = sort.value;
      var visible = 0;
      rows.sort(function (a, b) {
        var av = a.getAttribute("data-" + key), bv = b.getAttribute("data-" + key);
        if (key === "updated" || key === "created") return bv < av ? -1 : bv > av ? 1 : 0;
        if (key === "rating") {
          var d = Number(bv) - Number(av);
          return d || Number(b.getAttribute("data-reviews")) - Number(a.getAttribute("data-reviews"));
        }
        return Number(bv) - Number(av);
      });
      rows.forEach(function (r) {
        var ok = (!term || r.getAttribute("data-name").indexOf(term) >= 0) && (!c || r.getAttribute("data-category") === c);
        r.hidden = !ok;
        if (ok) visible++;
        list.appendChild(r);
      });
      none.hidden = visible > 0;
      showKnown(term);
    }

    function showKnown(term) {
      if (!known) return;
      if (term.length < 2) { known.hidden = true; return; }
      var render = function () {
        var ul = $("ul", known);
        ul.textContent = "";
        var hits = knownData.filter(function (k) {
          return k.name.toLowerCase().indexOf(term) >= 0 || k.repo.toLowerCase().indexOf(term) >= 0;
        }).slice(0, 20);
        hits.forEach(function (k) {
          var li = el("li", {});
          li.appendChild(el("a", { href: "https://github.com/" + k.repo, rel: "noopener nofollow" }, k.name));
          li.appendChild(el("span", { "class": "muted" }, " " + k.repo + " · ☆ " + k.stars));
          ul.appendChild(li);
        });
        known.hidden = hits.length === 0;
      };
      if (knownData) { render(); return; }
      api("GET", "/api/v1/known.json").then(function (data) { knownData = data.plugins || []; render(); })
        .catch(function () { knownData = []; });
    }

    [q, cat, sort].forEach(function (input) { input.addEventListener("input", apply); input.addEventListener("change", apply); });
    apply();
  }

  var plugin = $("[data-plugin]");
  if (plugin) initPlugin(plugin);
  var list = $("[data-list]");
  if (list) initBrowse(list);
})();
