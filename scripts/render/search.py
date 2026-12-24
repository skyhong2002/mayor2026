"""`/search/` — client-side full-text search over every roster post.

Writes site/data/search-index.json: compact records, newest first
  {id, c candidateId, p platform, t epoch, x text[:300], i imageUrl|null,
   a imageAspect, o topics, n intent type, u url, r intent confidence}
pages/search.js expands them back to post-like objects for MO.postHTML.
"""

from __future__ import annotations

import json
from typing import Any, Dict

from . import shell as S
from .home import safe_http

INDEX_PATH = S.SITE_ROOT / "data" / "search-index.json"
TEXT_LIMIT = 300
PLATFORMS = ("facebook", "instagram", "threads", "youtube", "x", "website", "podcast")


def _record(post: Dict[str, Any]) -> Dict[str, Any]:
    intent = post.get("postingIntent") if isinstance(post.get("postingIntent"), dict) else {}
    conf = intent.get("confidence")
    text = (post.get("text") or "").strip()
    return {
        "id": post.get("id"),
        "c": post.get("candidateId"),
        "p": post.get("platform") or "website",
        "t": S.epoch(post.get("postedAt")),
        "x": text[:TEXT_LIMIT] + ("…" if len(text) > TEXT_LIMIT else ""),
        "i": post.get("imageUrl") or None,
        "a": post.get("imageAspect"),
        "o": [t for t in (post.get("topics") or []) if t],
        "n": intent.get("type") or None,
        "u": safe_http(post.get("url")),
        "r": round(float(conf), 2) if isinstance(conf, (int, float)) else None,
    }


def write_index(data) -> int:
    records = [_record(p) for p in data.all_posts()]
    cands = [{k: c.get(k) for k in ("id", "name", "city", "party", "avatarUrl")} for c in data.candidates]
    payload = {"version": 1, "generatedAt": data.generated_at.isoformat(), "count": len(records),
               "candidates": cands, "posts": records}
    S.write_text(INDEX_PATH, json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    return len(records)


def _chip_row(label: str, key: str, items) -> str:
    chips = "".join(S.render_chip(text, pressed=False, city=city, icon_name=ic,
                                  attrs={"data-fk": key, "data-fv": value})
                    for value, text, city, ic in items)
    return (f'<div class="filter-row"><span class="filter-label">{S.esc(label)}</span>'
            f'<div class="chips">{chips}</div></div>')


def render(data) -> None:
    count = write_index(data)
    city_row = _chip_row("城市", "city", [(c, S.city_label(c), c, None) for c in S.CITY_ORDER if c in S.SIX_CITIES or any(x.get("city") == c for x in data.candidates)])
    plat_row = _chip_row("平台", "platform", [(p, S.PLATFORM_LABELS.get(p, p), None, p) for p in PLATFORMS])
    intent_seg = (
        '<div class="filter-row"><span class="filter-label">動機</span>'
        '<div class="seg" role="group" aria-label="發文動機">'
        '<button type="button" data-fk="intent" data-fv="" aria-pressed="true">全部</button>'
        '<button type="button" data-fk="intent" data-fv="self_initiated" aria-pressed="false">主動發文</button>'
        '<button type="button" data-fk="intent" data-fv="responsive" aria-pressed="false">回應他方觀點</button>'
        "</div></div>"
    )
    suggestions = "".join(
        f'<a class="chip" href="/search/?q={S.esc(k)}">{S.esc(k)}</a>'
        for k in ("捷運", "社宅", "長照", "托育", "淹水", "空污", "治安", "預算"))
    body = (
        S.page_head("搜尋", (f"搜尋 {count:,} 則縣市長候選人的公開發文，由新到舊排列。輸入姓名、選舉區或村里，也會列出 2026 候選人名單中符合的人。" if count
                           else "搜尋候選人官方公開發文的內文與候選人姓名。目前資料庫還沒有貼文，資料重建完成後即可搜尋。"))
        + '<div class="search-layout">'
        + '<details class="search-side" open aria-label="篩選">'
          '<summary class="side-title"><span>篩選</span><span class="filter-count" data-filter-count hidden></span>'
          '<span class="side-toggle" aria-hidden="true"></span></summary>'
          f'<div class="search-filters">{city_row}{plat_row}{intent_seg}</div></details>'
        + '<div class="search-main">'
          '<form class="search-box" role="search" action="/search/" method="get">'
          '<label class="sr-only" for="search-q">搜尋貼文</label>'
          f'<span class="search-icon" aria-hidden="true">{S.icon("search")}</span>'
          '<input class="input" id="search-q" name="q" type="search" autocomplete="off" enterkeyhint="search" '
          'placeholder="關鍵字，例如：捷運" autofocus>'
          "</form>"
        + '<section class="card search-cands" id="search-cands" hidden aria-label="候選人名單結果">'
          '<h2 class="side-title">2026 候選人名單</h2><div class="search-cands-body"></div>'
          '<a class="link-more search-cands-more" href="/elections/">在候選人名單查看</a></section>'
        + '<p class="search-count" id="search-count" role="status" aria-live="polite"></p>'
        + '<div class="feed search-results" id="search-results">'
        + S.render_empty("輸入關鍵字開始搜尋", "可以輸入多個關鍵字（以空白分隔），也可以只用城市、平台篩選瀏覽最新貼文。")
        + "</div>"
        + '<div class="feed-more" id="search-more" hidden><button class="btn btn-sm" type="button">顯示更多結果</button></div>'
        + '<noscript><div class="notice" data-tone="warn"><p>搜尋需要啟用 JavaScript。'
          '也可以到<a href="/source/">候選人目錄</a>瀏覽各候選人的完整貼文。</p></div></noscript>'
        + f'<p class="snapshot">資料快照：{S.esc(S.fmt_time_tpe(data.generated_at.isoformat(), True))}（GMT+8）・'
          "搜尋只比對每則貼文的前 300 字；請點原文查看完整內容。</p>"
        + "</div>"
        + '<aside class="search-aside" aria-label="搜尋結果概況">'
          '<section class="card search-dist" id="search-dist" hidden><h2 class="side-title">結果分布</h2>'
          '<p class="xs muted" id="search-dist-note"></p><div class="search-dist-body"></div></section>'
          f'<section class="card search-suggest"><h2 class="side-title">常見關鍵字</h2><div class="chips">{suggestions}</div>'
          '<p class="xs muted">搜尋比對貼文前 300 字與候選人姓名，不分大小寫；多個關鍵字以空白分隔，須全部出現。</p></section>'
          "</aside>"
        + "</div>"
    )
    html = S.layout("search", "搜尋", "搜尋 2026 地方選舉候選人（姓名、選舉區、村里）與直轄市長與縣市長候選人在官方帳號的公開發文。",
                    "/search/", body, extra_css=["pages/search.css"], extra_js=["pages/search.js"])
    S.write_page("/search/", html)
