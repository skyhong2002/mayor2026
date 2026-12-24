"""Evidence-first policy comparison review, rendered from a verified snapshot."""
from __future__ import annotations

from collections import Counter
import copy
import datetime as dt
import gzip
import json
from pathlib import Path
import re
import shutil
from urllib.parse import urlsplit

from . import shell as S


def link(url: str, label: str) -> str:
    if urlsplit(url).scheme not in ("https", "http"):
        return S.esc(label)
    return f'<a href="{S.esc(url)}" target="_blank" rel="noopener noreferrer">{S.esc(label)} ↗</a>'


def avatar_asset(candidate: dict, out: Path) -> tuple[Path, str]:
    """Return a real or deterministic fallback avatar for every candidate."""
    avatar_dir = out / "assets" / "comparison-avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    candidate_id = candidate["id"]
    real_exts = (".webp", ".png", ".jpg", ".jpeg")
    sources = [
        S.PROJECT_ROOT / "site" / "assets" / "comparison-avatars" / (candidate_id + ext)
        for ext in real_exts
    ] + [
        S.ASSETS_DIR / "comparison-avatars" / (candidate_id + ext)
        for ext in real_exts
    ]
    sources.append(S.PROJECT_ROOT / "private/comparison-taipei/inputs/avatars" / (candidate_id + ".webp"))
    for source in sources:
        if source.is_file():
            dest = avatar_dir / source.name
            if source.resolve() != dest.resolve():
                shutil.copy2(source, dest)
            return dest, "/assets/comparison-avatars/" + dest.name

    # One neutral tone for everybody: a per-person hue could read as a party colour.
    fallback = avatar_dir / (candidate_id + ".svg")
    fallback.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80">'
        '<rect width="80" height="80" rx="40" fill="#E4E2EC"/>'
        '<text x="40" y="52" text-anchor="middle" font-family="Noto Sans TC,PingFang TC,sans-serif" font-size="34" '
        f'font-weight="700" fill="#47455A">{S.esc((candidate.get("name") or "?")[:1])}</text></svg>',
        encoding="utf-8",
    )
    return fallback, "/assets/comparison-avatars/" + fallback.name


def day(value: str) -> str:
    if not value:
        return "發布日期不詳"
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo:
            parsed = parsed.astimezone(dt.timezone(dt.timedelta(hours=8)))
        return parsed.date().isoformat()
    except ValueError:
        return "發布日期不詳"


def evidence(claim: dict, source: dict) -> str:
    date = day(source["postedAt"])
    kind = "官網原文" if source["kind"] == "policy" else source["platform"]
    heading = f'<span>原頁小標：{S.esc(claim["sourceHeading"])}</span>' if claim["sourceHeading"] and re.sub(r"\s+", "", claim["sourceHeading"]) in re.sub(r"\s+", "", source["text"]) else ""
    return (f'<article class="claim-evidence" id="claim-{claim["id"]}" data-source-id="{S.esc(source["id"])}">'
            f'<div class="evidence-meta"><span class="chip-soft">{S.esc(claim["assertionType"])}</span><span>{S.esc(date)}</span><span>{S.esc(kind)}</span></div>'
            f'<blockquote>{S.esc(claim["quote"])}</blockquote>'
            f'<p class="evidence-meta">{heading}{link(source["url"], "查看原始來源")}</p></article>')


def position_copy(value: str) -> str:
    """Delete editorial qualifications; retain policy requirements and numbers.

    This changes presentation only. Direct quotations and private analysis stay
    intact, and tentative verbs such as 研議 are never converted into promises.
    """
    editorial = re.compile(
        r"(?:需|須|待)(?:再|進一步)?(?:核對|釐清)"
        r"|不能(?:直接|逕)?(?:視為|當成|等同|據此|由此|互相|與.+比)"
        r"|不宜(?:直接|改寫|將|視為)|不代表"
        r"|(?:無法|不足以)(?:直接)?(?:認定|判定|比較|證明)"
        r"|(?:本題|同題)(?:該則|完整)?引(?:文|句)"
        r"|(?:相關|兩段|這兩段|所附|該段)?引(?:文|句).*(?:未提|未交代|未明|不足)"
        r"|(?:收錄|統計|比較).*(?:口徑|期間|範圍).*(?:不同|不明)"
        r"|(?:並非|不是|非)(?:新增政策承諾|已完成(?:改善)?的?成果|其他人的直接陳述)"
        r"|^(?:這些|此處|此段|這|此|上述).*(?:屬|是|為).*(?:成果自述|問題診斷|監督說法|陳述|批評|願景|供給預估)"
    )
    sentences = []
    for sentence in re.split(r"[。！？]", value):
        clauses = []
        for clause in re.split(r"[，；]", sentence):
            clause = clause.strip()
            if clause and not editorial.search(clause):
                clauses.append(clause)
        if clauses:
            sentences.append("，".join(clauses))
    return "。".join(sentences) + ("。" if sentences else "")


def listed_ids(candidates: list[dict], source_counts: Counter) -> set[str]:
    """Candidates shown by default: those with sources, or everyone when nobody has any."""
    return {c["id"] for c in candidates if source_counts[c["id"]]} or {c["id"] for c in candidates}


def render_question(q: dict, candidates: list[dict], claims: dict, sources: dict, source_counts: Counter) -> str:
    listed = listed_ids(candidates, source_counts)
    by_candidate = {r["candidateId"]: r for r in q["rows"]}
    cards = []
    search = [q["title"]]
    for candidate in candidates:
        cid = candidate["id"]
        row = by_candidate.get(cid)
        if row:
            rows = [claims[i] for i in row["claimIds"]]
            kinds = "、".join(dict.fromkeys(c["assertionType"] for c in rows))
            summary = position_copy(row["summary"]) if row["verified"] else ""
            search.extend([candidate["name"], summary] + [c["quote"] + c["subtopic"] + c["sourceHeading"] for c in rows])
            body = (f'<p class="position-kind">{S.esc(kinds)}</p>'
                    + (f'<p class="position-summary">{S.esc(summary)}</p>' if summary else '')
                    + f'<details class="row-evidence"><summary>原文 · {len(rows)}</summary>'
                    + "".join(evidence(c, sources[c["sourceId"]]) for c in rows) + '</details>')
            cls = "has-claims"
        elif not source_counts[cid]:
            body = '<span class="empty-position">來源尚未取得</span>'
            cls = "no-source"
        else:
            body = '<span class="empty-position">—</span><span class="sr-only">本題無收錄主張</span>'
            cls = "no-position"
        hidden = '' if cid in listed else ' hidden'
        cards.append(f'<td class="position {cls}" data-candidate="{cid}" data-name="{S.esc(candidate["name"])}" headers="candidate-{cid} {q["id"]}-title"{hidden}>{body}</td>')
    comparable = "true" if len(by_candidate) > 1 else "false"
    claim_candidates = ','.join(by_candidate)
    return (f'<tr class="mobile-question-heading"><th colspan="7" data-table-span><a href="#{q["id"]}">{S.esc(q["title"])}</a></th></tr>'
            f'<tr class="comparison-question" id="{q["id"]}" data-claim-candidates="{S.esc(claim_candidates)}" data-comparable="{comparable}" data-search="{S.esc(" ".join(search).lower())}">'
            f'<th scope="row" class="question-label" id="{q["id"]}-title"><a href="#{q["id"]}">{S.esc(q["title"])}</a></th>'
            + "".join(cards) + '</tr>')


def render_facet(facet: dict, questions: dict, candidates: list[dict], claims: dict, sources: dict, source_counts: Counter, topic_name: str = "") -> str:
    highlights = {r['candidateId']: r for r in facet['rows']}
    listed = listed_ids(candidates, source_counts)
    cards, search, anchored = [], [topic_name, facet['title']], set()
    for candidate in candidates:
        cid = candidate['id']
        matching = [(questions[qid], row) for qid in facet['questionIds']
                    for row in questions[qid]['rows'] if row['candidateId'] == cid]
        if matching:
            row = highlights[cid]
            points = [position_copy(p['text']) for p in row['highlights']]
            search.extend([candidate['name']] + points)
            details = []
            for q, original in matching:
                refs = [claims[ref] for ref in original['claimIds']]
                summary = position_copy(original['summary']) if original['verified'] else ''
                searchable = ' '.join([q['title'], summary] + [c['quote'] + c['subtopic'] + c['sourceHeading'] for c in refs])
                search.append(searchable)
                qid = q['id'] if q['id'] not in anchored else q['id'] + '--' + cid
                anchored.add(q['id'])
                details.append(f'<section class="facet-detail" id="{S.esc(qid)}" data-detail-search="{S.esc(searchable.lower())}">'
                               f'<h3>{S.esc(q["title"])}</h3>'
                               + (f'<p>{S.esc(summary)}</p>' if summary else '')
                               + f'<details class="detail-quotes"><summary>原文 · {len(refs)}</summary>'
                               + ''.join(evidence(c, sources[c['sourceId']]) for c in refs) + '</details></section>')
            body = '<ul class="facet-highlights">' + ''.join(f'<li>{S.esc(point)}</li>' for point in points if point) + '</ul>'
            body += f'<details class="row-evidence facet-evidence"><summary>細項與原文 · {len(matching)}</summary>' + ''.join(details) + '</details>'
            cls = 'has-claims'
        elif not source_counts[cid]:
            body, cls = '<span class="empty-position">來源尚未取得</span>', 'no-source'
        else:
            body, cls = '<span class="empty-position">—</span><span class="sr-only">本項無收錄主張</span>', 'no-position'
        hidden = '' if cid in listed else ' hidden'
        cards.append(f'<td class="position {cls}" data-candidate="{cid}" data-name="{S.esc(candidate["name"])}" headers="candidate-{cid} {facet["id"]}-title"{hidden}>{body}</td>')
    ids = ','.join(highlights)
    comparable = 'true' if len(highlights) > 1 else 'false'
    return (f'<tr class="mobile-question-heading"><th colspan="7" data-table-span><a href="#{facet["id"]}">{S.esc(facet["title"])}</a></th></tr>'
            f'<tr class="comparison-question comparison-facet" id="{facet["id"]}" data-claim-candidates="{S.esc(ids)}" data-comparable="{comparable}" data-search="{S.esc(" ".join(search).lower())}">'
            f'<th scope="row" class="question-label" id="{facet["id"]}-title"><a href="#{facet["id"]}">{S.esc(facet["title"])}</a></th>'
            + ''.join(cards) + '</tr>')


def render_review(data: dict, out: Path, *, review: bool = True, compact: dict | None = None,
                  tracked: frozenset[str] | set[str] = frozenset()) -> None:
    # Rejected prose belongs to the private diagnostic snapshot, never the
    # public HTML, search attributes or downloadable JSON.
    if compact is not None:
        from comparison_facets import validate_facets
        validate_facets(compact, data)
    data = copy.deepcopy(data)
    text_scope = "本次先分析可取得的文字內容；圖片內文字、影片語音及未取得的選舉公報尚未納入。"
    if text_scope not in data["limitations"]:
        data["limitations"].append(text_scope)
    for topic in data["topics"]:
        topic["briefFindings"] = [{"text": finding["text"], "claimIds": finding["claimIds"], "verified": True}
                                  for finding in topic.get("briefFindings", []) if finding["verified"]]
        for question in topic["questions"]:
            if not question["summaryVerified"]:
                question["summary"] = ""
                question["relation"] = "尚無法比較"
            for row in question["rows"]:
                if not row["verified"]:
                    row["summary"] = ""
            question.pop("verification", None)
            for row in question["rows"]:
                row.pop("verificationReason", None)
        # Prioritise questions with a verified comparison, keeping every
        # remaining heading accessible.
        topic["questions"].sort(key=lambda q: (not (q["summaryVerified"] and q["relation"] != "尚無法比較"), q["title"]))
    sources = {s["id"]: s for s in data["sources"]}
    claims = {c["id"]: c for c in data["claims"]}
    source_counts = Counter(s["candidateId"] for s in sources.values())
    post_counts = Counter(s["candidateId"] for s in sources.values() if s["kind"] == "post")
    candidates = sorted(data["candidates"], key=lambda c: (-post_counts[c["id"]], c["number"] is None, c["number"] or 0))
    data["candidates"] = candidates
    listed = listed_ids(candidates, source_counts)
    selected_count = len(listed)
    without_source = sum(not source_counts[c["id"]] for c in candidates)
    race = data.get('race', {'id': 'taipei', 'name': '臺北市'})
    city, city_name = race['id'], race['name']
    route_path = f'/compare/{city}/'
    from comparison_races import COUNTIES
    city_options = ''.join(f'<option value="/compare/{slug}/"' + (' selected' if slug == city else '') + f'>{S.esc(name)}</option>' for slug, name, _ in COUNTIES)
    compact_topics = {t['id']: t for t in compact['topics']} if compact is not None else {}
    question_count = sum(len(compact_topics[t['id']]['facets']) if compact is not None else len(t['questions']) for t in data['topics'])
    topic_options, topic_sections = [], []
    for topic in data['topics']:
        tid, title = topic['id'], topic['name']
        items = compact_topics[tid]['facets'] if compact is not None else topic['questions']
        topic_options.append(f'<label><input type="checkbox" data-topic-filter="{tid}"><span>{S.esc(title)}</span><small>{len(items)}</small></label>')
        empty = '<tr class="empty-topic"><th scope="row">目前無收錄主張</th>' + ''.join(f'<td data-candidate="{c["id"]}" data-name="{S.esc(c["name"])}"' + ('' if c['id'] in listed else ' hidden') + '>—</td>' for c in candidates) + '</tr>' if not items else ''
        qmap = {q['id']: q for q in topic['questions']}
        rendered = ''.join(render_facet(item, qmap, candidates, claims, sources, source_counts, title) if compact is not None
                           else render_question(item, candidates, claims, sources, source_counts) for item in items)
        topic_sections.append(f'<tbody class="comparison-topic" id="topic-{tid}" data-topic="{tid}" data-topic-name="{S.esc(title)}">'
                              f'<tr class="topic-divider"><th colspan="{selected_count + 1}" data-table-span><h2>{S.esc(title)}</h2><span>{len(items)} 個比較項目</span></th></tr>'
                              + empty + rendered + '</tbody>')
    candidate_headers = []
    for c in candidates:
        count = source_counts[c["id"]]
        policy_count = count - post_counts[c["id"]]
        state = f'{post_counts[c["id"]]:,} 則貼文' if count else "來源尚未取得"
        if policy_count:
            state += f' · {policy_count} 篇官網文字'
        _, avatar_url = avatar_asset(c, out)
        c["avatarUrl"] = avatar_url.lstrip("/")
        portrait = f'<img class="candidate-portrait" src="{S.esc(avatar_url)}" alt="" width="56" height="56" decoding="async">'
        hidden = '' if c["id"] in listed else ' hidden'
        ballot = f'<span class="ballot-number"><span class="sr-only">號次 </span>{c["number"]}</span>' if c['number'] is not None else ''
        if c['number'] is None:
            state = '號次待公告 · ' + state
        shown_name = (f'<a href="/{city}/{S.esc(c["id"])}/" title="看{S.esc(c["name"])}的全部貼文">{S.esc(c["name"])}</a>'
                      if c["id"] in tracked else S.esc(c["name"]))
        candidate_headers.append(f'<th scope="col" id="candidate-{c["id"]}" data-candidate="{c["id"]}"{hidden}>'
                                 f'<div class="candidate-photo">{portrait}{ballot}</div><strong>{shown_name}</strong>'
                                 f'<span class="candidate-party">{S.esc(c["party"])}</span><small>{state}</small></th>')
    mobile_candidate_headers = []
    for c in candidates:
        avatar_url = c.get("avatarUrl")
        if avatar_url:
            mobile_portrait = f'<img src="/{S.esc(avatar_url)}" alt="" width="36" height="36" decoding="async">'
        else:
            mobile_portrait = f'<span class="mobile-sticky-initial" aria-hidden="true">{S.esc(c["name"][:1])}</span>'
        count = source_counts[c["id"]]
        hidden = '' if c["id"] in listed else ' hidden'
        number_label = str(c["number"]) if c["number"] is not None else "—"
        mobile_candidate_headers.append(
            f'<div class="mobile-sticky-candidate" data-candidate="{c["id"]}"{hidden}>'
            f'<span class="mobile-sticky-photo">{mobile_portrait}</span><span class="mobile-sticky-copy"><span class="mobile-sticky-name">{S.esc(c["name"])}</span><small class="mobile-sticky-meta">{S.esc(number_label)} · {S.esc(c["party"])}</small></span></div>'
        )
    last_post = max((s["postedAt"] for s in sources.values() if s["kind"] == "post" and s["postedAt"]), default='')
    freshness = '貼文更新至 ' + day(last_post) if last_post else '資料整理於 ' + day(data['generatedAt'])
    failures = data.get("policyFailures", [])
    if failures:
        raise ValueError("cannot call all policy pages complete with fetch failures")
    candidate_controls = "".join(f'<label><input type="checkbox" data-candidate-filter="{c["id"]}"' + (' checked' if c['id'] in listed else '') + f'><span>{c["number"] if c["number"] is not None else "號次待公告"} {S.esc(c["name"])}</span>' + ('' if source_counts[c['id']] else '<small>尚無來源</small>') + '</label>' for c in candidates)
    candidate_cols = ''.join(f'<col data-candidate="{c["id"]}"' + ('' if c['id'] in listed else ' hidden') + '>' for c in candidates)
    roster = "" if review else S.mayor_roster_path(city)
    roster_link = f'<a href="{roster}" class="all-races-link">號次與公告名單</a>' if roster else ""
    coverage = ""
    if without_source and selected_count < len(candidates):
        coverage = (f'<p class="coverage-line">{len(candidates)} 位候選人中，{without_source} 位尚未取得可引用的公開來源，'
                    '預設不列出；這不代表沒有政見。<button type="button" id="toggle-unsourced" class="text-button" hidden>全部列出</button></p>')
    elif without_source:
        coverage = '<p class="coverage-line">這個選區的候選人都還沒有可引用的公開來源；這不代表沒有政見。</p>'
    body = f'''<div class="container comparison-app">
      <header class="comparison-intro"><div class="comparison-location"><p class="eyebrow">2026 {S.esc(city_name)}長選舉</p><label class="city-switch-label"><span>切換縣市</span><select id="comparison-city" aria-label="切換比較縣市">{city_options}</select></label><a href="/compare/" class="all-races-link">全部縣市</a>{roster_link}</div><h1>{S.esc(city_name)}長政見比較</h1>
      <p class="snapshot-line">{len(data["topics"])} 類議題 · {S.esc(freshness)}</p>{coverage}</header>
      <div class="comparison-toolbar">
        <details class="candidate-menu topic-menu"><summary><span id="selected-topic-label">所有議題</span><span aria-hidden="true">⌄</span></summary><fieldset><legend class="sr-only">選擇要比較的議題，可複選</legend><div class="topic-menu-heading"><strong>選擇議題 · 可複選</strong><button type="button" id="all-topics" class="text-button">顯示全部</button></div>{''.join(topic_options)}</fieldset></details>
        <details class="candidate-menu"><summary>比較對象 <span id="selected-candidate-count">{selected_count} / {len(candidates)}</span><span aria-hidden="true">⌄</span></summary><fieldset><legend class="sr-only">選擇比較對象</legend>{candidate_controls}</fieldset></details>
        <label class="search-control" for="comparison-search"><span class="sr-only">搜尋議題或原文</span><input id="comparison-search" type="search" placeholder="搜尋議題或原文" autocomplete="off"></label>
        <button type="button" id="clear-search" class="text-button">清除</button>
      </div>
      <div class="topic-selection" id="topic-selection" hidden aria-label="已選議題"></div>
      <div class="table-status"><span id="result-count" role="status" aria-live="polite">{question_count} 個比較項目</span><label><input type="checkbox" id="only-comparable">只看多人有主張</label><div class="seg view-seg" role="group" aria-label="手機閱讀方式" hidden><button type="button" data-compare-view="side" aria-pressed="true">並排</button><button type="button" data-compare-view="stack" aria-pressed="false">逐人</button></div><span class="table-hint">左右滑動看更多候選人</span></div>
      <div class="mobile-sticky-head" style="--candidate-count:{len(candidates)};--candidate-width:calc((100vw - 32px)/2)" aria-hidden="true"><div class="mobile-sticky-context" id="mobile-sticky-context">正在閱讀：{S.esc(data["topics"][0]["name"] if data["topics"] else "政見比較")}</div><div class="mobile-sticky-head-inner">{''.join(mobile_candidate_headers)}</div></div>
      <div class="comparison-table-scroll" style="--candidate-count:{selected_count}" tabindex="0" role="region" aria-label="候選人政見比較表">
        <table class="comparison-table"><caption class="sr-only">{S.esc(city_name)}長候選人政見比較，依議題與政策面向排列</caption>
          <colgroup><col class="question-column">{candidate_cols}</colgroup>
          <thead><tr><th scope="col" class="corner-cell"><span>比較項目</span><small>— 本項無收錄主張</small></th>{''.join(candidate_headers)}</tr></thead>
          {''.join(topic_sections)}
        </table>
        <div id="comparison-no-results" class="empty" hidden><p class="empty-title">沒有符合的比較項目</p><p class="empty-body">試試較短的關鍵字、增加議題，或取消「只看多人有主張」。</p><button type="button" id="reset-comparison" class="btn btn-sm">重設篩選</button></div>
      </div>
      </div>'''
    title = city_name + "長政見比較" + ("・Review" if review else "")
    html = S.layout("comparison", title, f"{city_name}{len(candidates)}位縣市長候選人，依政策面向並排比較重點，展開查看細項與原文證據。", route_path, body,
                    extra_css=("pages/comparison.css",), extra_js=("pages/comparison.js",), noindex=review,
                    body_class="comparison-detail")
    # This isolated review contains only its own route. Existing site navigation
    # opens the production pages instead of leading reviewers to broken links.
    if review:
        html = re.sub(r'href="(/(?!assets/|api/comparison\.json)[^"#]*)"', lambda m: 'href="' + S.BASE_URL + m.group(1) + '"', html)
    route = out / 'compare' / city
    route.mkdir(parents=True, exist_ok=True)
    (route / "index.html").write_text(html, encoding="utf-8")
    if review:
        (out / "index.html").write_text(f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={route_path}"><a href="{route_path}">{S.esc(title)}</a>', encoding="utf-8")
        asset_out = out / "assets"
        asset_out.mkdir(parents=True, exist_ok=True)
        for path in S.ASSETS_DIR.rglob("*"):
            if path.is_file() and path.suffix in (".css", ".js", ".svg"):
                dest = asset_out / path.relative_to(S.ASSETS_DIR)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dest)
    (out / "api").mkdir(exist_ok=True)
    if compact is not None:
        from comparison_facets import snapshot_hash
        public_compact = copy.deepcopy(compact)
        public_compact["snapshotHash"] = snapshot_hash(data)
        data["compactComparison"] = public_compact
    api_dir = out / 'api' / 'comparisons'
    api_dir.mkdir(parents=True, exist_ok=True)
    public_json = json.dumps(data, ensure_ascii=False, indent=2)
    (api_dir / (city + '.json')).write_text(public_json, encoding='utf-8')
    if city == 'taipei':
        (out / "api/comparison.json").write_text(public_json, encoding="utf-8")
    if review:
        (out / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    print(f"comparison rendered: {route / 'index.html'}; {question_count} comparison items")


def render(_data) -> None:
    """Publish the reviewed, sanitized snapshot on every ordinary site build.

    No inference or production feed mutation takes place during rendering.
    Missing or invalid snapshots fail the build instead of deleting this route.
    """
    from build_issue_comparisons import validate_snapshot

    from comparison_facets import validate_facets
    from comparison_races import COUNTIES
    snapshots = []
    for city, name, _ in COUNTIES:
        root = S.PROJECT_ROOT / 'data/comparisons'
        with gzip.open(root / (city + '.json.gz'), 'rt', encoding='utf-8') as stream:
            snapshot = json.load(stream)
        with gzip.open(root / (city + '-facets.json.gz'), 'rt', encoding='utf-8') as stream:
            compact = json.load(stream)
        if city != 'taipei' and snapshot.get('race', {}).get('id') != city:
            raise ValueError('Comparison snapshot belongs to another county')
        validate_snapshot(snapshot)
        validate_facets(compact, snapshot)
        snapshots.append((city, name, snapshot, compact))
    races = []
    tracked = frozenset(getattr(_data, "by_id", None) or ())
    for city, name, snapshot, compact in snapshots:
        render_review(snapshot, S.SITE_ROOT, review=False, compact=compact, tracked=tracked)
        source_counts = Counter(s['candidateId'] for s in snapshot['sources'])
        post_counts = Counter(s['candidateId'] for s in snapshot['sources'] if s['kind'] == 'post')
        ordered_candidates = sorted(snapshot['candidates'], key=lambda c: (-post_counts[c['id']], c.get('number') is None, c.get('number') or 0))
        preview_candidates = []
        for candidate in ordered_candidates:
            _, avatar_url = avatar_asset(candidate, S.SITE_ROOT)
            preview_candidates.append({
                'id': candidate['id'], 'name': candidate['name'], 'party': candidate.get('party', ''),
                'number': candidate.get('number'), 'postCount': post_counts[candidate['id']],
                'avatar': avatar_url,
            })
        races.append({'id': city, 'name': name, 'candidateCount': len(snapshot['candidates']),
                      'sourceCandidateCount': len({s['candidateId'] for s in snapshot['sources']}),
                      'facetCount': sum(len(t['facets']) for t in compact['topics']),
                      'questionCount': sum(len(t['questions']) for t in snapshot['topics']),
                      'claimCount': len(snapshot['claims']), 'analysisAt': snapshot['analysisAt'],
                      'path': f'/compare/{city}/', 'dataUrl': f'/api/comparisons/{city}.json',
                      'candidates': preview_candidates})
    render_hub(races, S.SITE_ROOT)


def render_hub(races: list[dict], out: Path):
    map_asset = S.PROJECT_ROOT / 'scripts/assets/taiwan-map.svg'
    if not map_asset.is_file():
        raise FileNotFoundError(f'missing comparison map asset: {map_asset}')
    # Copy hub assets before layout() computes the cache-busting hash.
    asset_out = out / 'assets' / 'pages'
    asset_out.mkdir(parents=True, exist_ok=True)
    for asset_name in ('comparison.css', 'comparison-hub.js'):
        asset_path = S.PROJECT_ROOT / 'site' / 'assets' / 'pages' / asset_name
        dest = asset_out / asset_name
        if asset_path.is_file() and (not dest.exists() or not asset_path.samefile(dest)):
            shutil.copy2(asset_path, dest)
    S.asset_hash.cache_clear()
    map_markup = map_asset.read_text(encoding='utf-8')
    # The source map already contains the geographic anchor for every county.
    # Reuse those text anchors for leader lines so the labels continue to track
    # the map if the asset is adjusted later (including moved offshore islands).
    map_regions = {}
    region_re = re.compile(
        r'<a class="taiwan-map-region" href="([^"]+)"(?: transform="translate\(([^)]+)\)")?[^>]*aria-label="([^"]+)"[^>]*>.*?'
        r'<text[^>]*?x="([0-9.]+)"[^>]*?y="([0-9.]+)"[^>]*>(.*?)</text>', re.S)
    for match in region_re.finditer(map_markup):
        href, transform, aria, x, y, label = match.groups()
        tx = ty = 0.0
        if transform:
            bits = transform.replace(',', ' ').split()
            tx, ty = float(bits[0]), float(bits[1])
        map_regions[href.rstrip('/').split('/')[-1]] = {
            'x': float(x) + tx, 'y': float(y) + ty, 'label': label.strip(), 'aria': aria,
        }
    # Labels go above every region; inside its own region a neighbour painted later would cover it.
    labels = []

    def lift_label(match: re.Match) -> str:
        block = match.group(0)
        text = re.search(r'<text class="taiwan-map-label.*?</text>', block, re.S)
        if not text:
            return block
        shift = f' transform="translate({match.group(2)})"' if match.group(2) else ''
        county = S.esc(match.group(1).rstrip('/').split('/')[-1])
        labels.append(f'<g{shift}>' + text.group(0).replace('<text ', f'<text data-county="{county}" ', 1) + '</g>')
        return block.replace(text.group(0), '')
    map_markup = re.sub(r'<a class="taiwan-map-region" href="([^"]+)"(?: transform="translate\(([^)]+)\)")?.*?</a>',
                        lift_label, map_markup, flags=re.S)
    map_markup = map_markup.replace('</svg>', '<g aria-hidden="true">' + ''.join(labels) + '</g></svg>')
    # Put half the races on each side of the map. Splitting by the map anchor's
    # x position and sorting each side north-to-south keeps leader lines nearly
    # monotonic, so they do not form the web of crossings the old grid created.
    callouts, leaders = [], []
    map_left, map_top, map_width, map_height = 220, 38, 560, 640
    by_x = sorted(races, key=lambda r: map_regions.get(r['id'], {'x': 240.0})['x'])
    left_ids = {r['id'] for r in by_x[:len(by_x) // 2]}
    layout_races = []
    for side, group in (('left', [r for r in races if r['id'] in left_ids]),
                        ('right', [r for r in races if r['id'] not in left_ids])):
        layout_races.extend((side, r) for r in sorted(group, key=lambda r: map_regions.get(r['id'], {'y': 250.0})['y']))
    for index, (side, race) in enumerate(layout_races):
        anchor = map_regions.get(race['id'], {'x': 240.0, 'y': 250.0})
        anchor_x = map_left + (anchor['x'] - 100) / 280 * map_width
        anchor_y = map_top + (anchor['y'] - 80) / 370 * map_height
        row = index % 11
        label_x = 20 if side == 'left' else 800
        label_y = 24 + row * 61
        line_x = label_x + 188 if side == 'left' else label_x
        lines = f'<line x1="{line_x}" y1="{label_y + 24}" x2="{anchor_x:.1f}" y2="{anchor_y:.1f}" />'
        leaders.append(lines)
        preview_json = S.esc(json.dumps(race['candidates'], ensure_ascii=False, separators=(',', ':')))
        callouts.append(
            f'<a class="map-city-callout is-{side}" href="{S.esc(race["path"])}" data-city="{S.esc(race["id"])}" '
            f'data-path="{S.esc(race["path"])}" data-candidates="{preview_json}" '
            f'style="--callout-x:{label_x / 10:.2f}%;--callout-y:{label_y / 7.2:.2f}%;--line-x:{line_x / 10:.2f}%;--line-y:{(label_y + 24) / 7.2:.2f}%;--mobile-order:{races.index(race)}">'
            f'<span class="map-city-name">{S.esc(race["name"])}</span>'
            f'<span class="map-city-meta">{race["candidateCount"]} 人 · {race["facetCount"]} 項比較</span>'
            '</a>')
    leader_svg = ''.join(leaders)
    callout_markup = ''.join(callouts)

    def county_links(group: list[dict]) -> str:
        return ''.join(f'<li><a class="county-link" href="{S.esc(r["path"])}"><strong>{S.esc(r["name"])}</strong>'
                       f'<span>{r["candidateCount"]} 人 · {r["facetCount"]} 項</span></a></li>' for r in group)
    # Phones: map labels are only a few pixels high there, so a plain list leads and the map follows.
    county_list = ''.join(
        f'<h2>{label}</h2><ul>{county_links(group)}</ul>'
        for label, group in (('直轄市', [r for r in races if r['id'] in S.SIX_CITIES]),
                             ('縣（市）', [r for r in races if r['id'] not in S.SIX_CITIES])) if group)
    body = ('<div class="container comparison-app comparison-hub"><header class="comparison-intro">'
            '<h1>縣市長政見比較</h1><p class="comparison-hub-lede">選一個縣市，把同選區候選人的主張依議題並排，每一點都能展開原文。</p></header>'
            f'<nav class="comparison-county-list" aria-label="縣市清單">{county_list}</nav>'
            f'<section class="comparison-map-panel" aria-labelledby="comparison-map-heading"><h2 id="comparison-map-heading" class="sr-only">選擇縣市</h2>'
            '<p class="comparison-map-mobile-hint">也可以點地圖預覽該縣市的候選人</p>'
            f'<div class="comparison-map-stage" id="comparison-map-stage"><div class="comparison-map-graphic">{map_markup}</div>'
            f'<svg class="comparison-map-leaders" viewBox="0 0 1000 720" aria-hidden="true">{leader_svg}</svg>'
            f'<div class="comparison-map-callouts" aria-label="選擇比較縣市">{callout_markup}</div>'
            '<aside class="map-candidate-preview" id="map-candidate-preview" hidden aria-live="polite"><button class="map-preview-close" type="button" aria-label="關閉候選人預覽">×</button><div class="map-preview-body"></div></aside>'
            '</div></section></div>')
    html = S.layout('comparison', '縣市長政見比較', '全臺22縣市長候選人，同選區、同議題並排比較主張與原文。', '/compare/', body,
                    extra_css=('pages/comparison.css',), extra_js=('pages/comparison-hub.js',))
    route = out / 'compare'
    route.mkdir(parents=True, exist_ok=True)
    (route / 'index.html').write_text(html, encoding='utf-8')
    api = out / 'api/comparisons'
    api.mkdir(parents=True, exist_ok=True)
    (api / 'index.json').write_text(json.dumps({'version': 1, 'races': races}, ensure_ascii=False, indent=2), encoding='utf-8')
