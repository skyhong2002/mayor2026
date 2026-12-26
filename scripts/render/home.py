"""`/` — story strip + six-city feed deck (DESIGN.md §7.1).

Also writes the client-side load-more bundles under site/data/feed/:
  <city>.json   newest 400 posts of that city
  all.json      newest 400 posts overall
  c/<id>.json   newest 400 posts of one candidate (single-candidate columns)
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
from typing import Any, Dict, List

from . import shell as S

FEED_DIR = S.SITE_ROOT / "data" / "feed"
SSR_PER_COL = 10
BUNDLE_SIZE = 400
BADGE_WINDOW = dt.timedelta(hours=48)
BUNDLE_KEYS = ("id", "candidateId", "platform", "url", "postedAt", "text", "imageUrl", "imageAspect", "topics")


def safe_http(url: Any) -> str:
    """Only http(s) URLs may reach an href; anything else becomes ""."""
    u = str(url or "").strip()
    return u if u.lower().startswith(("http://", "https://")) else ""


def _slim(post: Dict[str, Any]) -> Dict[str, Any]:
    """Only the fields MO.postHTML reads."""
    out = {k: post.get(k) for k in BUNDLE_KEYS}
    out["url"] = safe_http(out.get("url"))
    intent = post.get("postingIntent")
    if isinstance(intent, dict) and intent.get("type"):
        out["postingIntent"] = {k: intent.get(k) for k in ("type", "label", "confidence", "reason")}
    return out


def _write_bundle(path, posts: List[Dict[str, Any]], generated: str, **meta: Any) -> None:
    payload = {"version": 1, "generatedAt": generated, **meta, "count": len(posts), "posts": [_slim(p) for p in posts]}
    S.write_text(path, json.dumps(payload, ensure_ascii=False, separators=(",", ":")))


def write_bundles(data, by_city: Dict[str, List[Dict[str, Any]]]) -> None:
    shutil.rmtree(FEED_DIR, ignore_errors=True)
    generated = data.generated_at.isoformat()
    for city in by_city:
        _write_bundle(FEED_DIR / f"{city}.json", by_city[city][:BUNDLE_SIZE], generated, city=city,
                      total=len(by_city[city]))
    _write_bundle(FEED_DIR / "all.json", data.all_posts()[:BUNDLE_SIZE], generated, city="all",
                  total=len(data.all_posts()))
    for c in data.candidates:
        posts = data.posts_for(c["id"])
        _write_bundle(FEED_DIR / "c" / f"{c['id']}.json", posts[:BUNDLE_SIZE], generated, candidate=c["id"],
                      total=len(posts))


# ---------------------------------------------------------------------------
# Story strip
# ---------------------------------------------------------------------------

def story_strip(data, ref) -> str:
    ordered = sorted(data.candidates, key=lambda c: S.epoch(c.get("latestPostAt")), reverse=True)
    items_by_city: Dict[str, List[str]] = {city: [] for city in active_cities(data)}
    for c in ordered:
        recent = 0
        for p in data.posts_for(c["id"]):  # newest first
            stamp = S.parse_ts(p.get("postedAt"))
            if ref is None:
                break
            if stamp is None or stamp > ref:
                continue
            if ref - stamp > BADGE_WINDOW:
                break
            recent += 1
        # Worded, below the name: a bare number on a portrait reads as a ballot number on an election site.
        fresh = f'<span class="story-new" aria-hidden="true">{recent} 則</span>' if recent else ""
        src = S.asset_abs(c.get("avatarUrl"))
        img = (f'<img src="{S.esc(src)}" alt="" width="58" height="58" loading="lazy" decoding="async">' if src
               else f'<span class="avatar-initial" aria-hidden="true">{S.esc(c["name"][:1])}</span>')
        label = f'{c["name"]}（{S.city_label(c.get("city"))}）' + (f"，快照前 48 小時 {recent} 則" if recent else "")
        items_by_city.setdefault(c.get("city"), []).append(
            f'<a class="story-item" href="/?candidate={S.esc(c["id"])}" data-candidate="{S.esc(c["id"])}" '
            f'data-party="{S.party_slug(c.get("party"))}" aria-label="{S.esc(label)}" title="{S.esc(label)}">'
            f'<span class="story-ring">{img}</span><span class="story-name">{S.esc(c["name"])}</span>{fresh}</a>'
        )
    # Grouped by city (fixed geographic order); inside a city, newest poster first.
    groups = "".join(
        f'<div class="story-group" data-city="{city}" role="group" aria-label="{S.esc(S.city_label(city, False))}">'
        f'<a class="story-city chip-city" data-city="{city}" href="/?city={city}">{S.esc(S.city_label(city))}</a>'
        f'<div class="story-items">{"".join(items)}</div></div>'
        for city, items in items_by_city.items() if items)
    legend = '<p class="story-legend">姓名下方為快照前 48 小時的發文數</p>' if ref else ""
    return legend + f'<nav class="story-strip" aria-label="候選人（依城市分組）">{groups}</nav>'


# ---------------------------------------------------------------------------
# Deck
# ---------------------------------------------------------------------------

def column(key: str, title: str, posts_html: str, city: str = "", extra_cls: str = "", total: int = 0) -> str:
    """One deck column. Markup mirrors colShell() in pages/home.js."""
    uid = key.replace(":", "-")
    city_attr = f' data-city="{S.esc(city)}"' if city else ""
    cls = "feed-col" + (f" {extra_cls}" if extra_cls else "")
    more = ('<div class="feed-more"><button class="btn btn-sm" type="button" data-act="more">載入更多</button></div>'
            if total > SSR_PER_COL else "")
    return (
        f'<section class="{cls}" data-col="{S.esc(key)}"{city_attr} aria-labelledby="col-{uid}-t">'
        f'<header class="feed-col-head"><span class="feed-col-dot" aria-hidden="true"></span>'
        f'<h2 class="feed-col-title" id="col-{uid}-t">{S.esc(title)}</h2>'
        f'<span class="feed-col-count" aria-live="polite"></span>'
        f'<div class="feed-col-tools" hidden>'
        f'<button class="col-btn" type="button" data-act="filter" aria-expanded="false" aria-controls="col-{uid}-f">'
        f'{S.icon("filter")}<span class="col-btn-label">篩選</span></button>'
        f'<button class="col-btn" type="button" data-act="remove" aria-label="移除「{S.esc(title)}」欄">{S.icon("close")}</button>'
        f'</div></header>'
        f'<div class="col-filters" id="col-{uid}-f" hidden></div>'
        f'<div class="col-body" tabindex="-1">{posts_html}{more}</div></section>'
    )


# Keep initial images independent of the external deck and shell scripts.
MEDIA_LOADER = """<script>
(function () {
  // Observe only server-rendered deck images. No script leaves the noscript originals.
  var deferred = document.querySelectorAll("#deck .feed-media img[hidden][srcset]");
  var mediaObserver = "IntersectionObserver" in window ? new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (!entry.isIntersecting) return;
      mediaObserver.unobserve(entry.target);
      entry.target.removeAttribute("srcset");
    });
  }, { rootMargin: "150px", scrollMargin: "100px" }) : null;
  deferred.forEach(function (img) {
    img.hidden = false;
    if (mediaObserver) mediaObserver.observe(img);
    else img.removeAttribute("srcset");
  });
})();
</script>"""


def deck(data, by_city: Dict[str, List[Dict[str, Any]]]) -> str:
    ctx = data.post_ctx(show_city=False, defer_media=True)
    cols = []
    for city in S.SIX_CITIES:  # default deck; other counties are added with 加欄
        posts = by_city.get(city, [])
        body = "".join(S.render_post(p, ctx) for p in posts[:SSR_PER_COL]) or S.render_empty(
            "這個城市尚無貼文", "本站目前沒有收錄；不代表候選人沒有發文。")
        cols.append(column(f"city:{city}", S.city_label(city, False), body, city, total=len(posts)))
    # Phone default (全部): hidden ≥700px until the deck script decides otherwise.
    all_posts = data.all_posts()
    all_ctx = data.post_ctx(defer_media=True)
    all_body = "".join(S.render_post(p, all_ctx) for p in all_posts[:SSR_PER_COL]) or S.render_empty(
        "目前尚無收錄貼文", "資料可能正在重建，不代表候選人沒有發文。",
        '<a class="btn btn-sm" href="/status/">查看資料狀態</a>')
    cols.insert(0, column("all", "全部城市", all_body, extra_cls="is-active is-phone-only", total=len(all_posts)))
    add = (
        '<div class="deck-add" hidden>'
        f'<button class="feed-col-add" type="button" aria-expanded="false" aria-controls="addcol-menu">'
        f'{S.icon("plus")}<span>加欄</span></button>'
        '<div class="addcol-menu" id="addcol-menu" role="group" aria-label="加入欄位" hidden></div></div>'
    )
    return f'<div class="feed-cols" id="deck" aria-label="貼文河道">{"".join(cols)}{add}</div>' + MEDIA_LOADER


def active_cities(data) -> List[str]:
    """Six municipalities always, then every other county that has a tracked candidate."""
    have = {c.get("city") for c in data.candidates}
    return [c for c in S.CITY_ORDER if c in S.SIX_CITIES or c in have]


def city_seg(data) -> str:
    """Phone city switcher: 全部 + six municipalities as tabs, the other counties in one select."""
    others = [c for c in active_cities(data) if c not in S.SIX_CITIES]
    btns = ['<button type="button" data-mcol="all" aria-pressed="true">全部</button>']
    btns += [f'<button type="button" data-mcol="city:{c}" aria-pressed="false">{S.city_label(c)}</button>'
             for c in S.SIX_CITIES]
    select = ""
    if others:
        options = "".join(f'<option value="city:{c}">{S.city_label(c, False)}</option>' for c in others)
        select = ('<select class="deck-county" aria-label="其他縣市"><option value="">其他縣市</option>'
                  f'{options}</select>')
    return ('<div class="deck-switch" hidden>'
            f'<div class="seg deck-seg" role="group" aria-label="切換城市">{"".join(btns)}</div>{select}</div>')


def boot_json(data) -> str:
    cands = [{k: c.get(k) for k in ("id", "name", "city", "party", "avatarUrl")} for c in data.candidates]
    payload = {"candidates": cands, "topics": list(S.TOPIC_SLUGS), "cities": active_cities(data), "defaultCities": S.SIX_CITIES,
               "perCol": SSR_PER_COL, "bundle": BUNDLE_SIZE, "v": S.epoch(data.generated_at.isoformat())}
    raw = (json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
           .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
           .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))
    return f'<script type="application/json" id="home-boot">{raw}</script>'


def render(data) -> None:
    by_city: Dict[str, List[Dict[str, Any]]] = {c: [] for c in active_cities(data)}
    for p in data.all_posts():
        city = (data.by_id.get(p.get("candidateId")) or {}).get("city")
        if city in by_city:
            by_city[city].append(p)
    write_bundles(data, by_city)

    generated = S.parse_ts((data.status or {}).get("generatedAt"))
    snap = S.fmt_time_tpe(generated, True)
    snapshot_time = (
        f'<time datetime="{generated.isoformat()}">'
        f'<span class="snap-year">{S.esc(snap.split("/", 1)[0])}/</span>{S.esc(snap.split("/", 1)[-1])}'
        '<span class="snap-tz">（GMT+8）</span><span class="snap-tz-short"> GMT+8</span></time>'
    ) if generated else "時間未記錄"
    head = (
        '<header class="home-head"><div class="home-title"><h1>縣市長候選人官方發文</h1>'
        # Below 1700px one short line: 快照 11/11 06:02・非官方・AI 分類 關於.
        f'<p class="snapshot"><span class="snap-label">資料</span>快照 {snapshot_time}'
        '<span class="snap-long">・非官方觀測站，貼文皆連回原文；議題與動機為 AI 分類，僅供參考。</span>'
        '<span class="snap-short"><span class="snap-dot">・</span>非官方・AI 分類僅供參考</span>'
        '<a href="/about/">關於本站</a></p>'
        '</div><nav class="home-tasks" aria-label="常用入口">'
        f'<a class="btn btn-sm" href="/elections/">{S.icon("ballot")}<span>查候選人號次</span></a>'
        f'<a class="btn btn-sm" href="/compare/">{S.icon("match")}<span>比較政見</span></a></nav></header>'
    )
    controls = city_seg(data) + '<div class="notice deck-banner" data-tone="info" hidden></div>'
    body = (
        head + S.snapshot_notice(generated, S.read_json("api/pipeline-runtime.json", {}) or {})
        + story_strip(data, generated)
        # Nothing collected at all is a site problem: say so once instead of blaming every city.
        + ("" if data.all_posts() else S.render_empty(
            "目前沒有可以顯示的貼文", "快照未收錄貼文，不代表候選人沒有發文。仍可查詢候選人名單與號次，或比較政見。",
            '<a class="btn btn-sm" href="/status/">查看資料狀態</a><a class="btn btn-sm" href="/elections/">查候選人號次</a>')
           + '<div hidden>')
        + controls + deck(data, by_city)
        + '<section class="empty deck-none" role="status" hidden></section>'
        + ("" if data.all_posts() else "</div>") + boot_json(data)
        + '<noscript><p class="snapshot">啟用 JavaScript 後可篩選、增減欄位與載入更多貼文；'
          '也可以到<a href="/source/">候選人目錄</a>瀏覽每位候選人的完整貼文。</p></noscript>'
    )
    jsonld = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": S.SITE_NAME,
        "alternateName": S.SITE_SHORT,
        "url": S.BASE_URL + "/",
        "inLanguage": "zh-Hant",
        "description": S.DEFAULT_DESCRIPTION,
        "potentialAction": {
            "@type": "SearchAction",
            "target": {"@type": "EntryPoint", "urlTemplate": S.BASE_URL + "/search/?q={search_term_string}"},
            "query-input": "required name=search_term_string",
        },
    }
    html = S.layout("home", f"{S.SITE_NAME}｜縣市長候選人最新發文", S.DEFAULT_DESCRIPTION, "/", body,
                    extra_css=["pages/home.css"], extra_js=["pages/home.js"], jsonld=jsonld,
                    body_class="layout-deck")
    S.write_page("/", html)
