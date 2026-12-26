#!/usr/bin/env python3
"""Build the synthetic data fixture used for before/after screenshots.

  python3 docs/design-review/tools/make_fixture.py SRC OUT

Everything on the pages is invented from a one-time random key: people, parties, accounts,
ballot numbers, post text, and also every quantity (posts per candidate, platform mix, topic
shares, dates, activity, roster sizes, comparison claims). No post history, roster or comparison
snapshot is read, so there is no mapping back to anybody. SRC only supplies the build scripts and
the generic policy questionnaire; its real names are used once, in memory, to check that none of
them appears in the result.

The result is OUT/full and OUT/empty (same people, zero posts); see build_snapshot.py. Build once and
use the same OUT for both versions of a comparison. Requires Pillow for the placeholder pictures.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import json
import random
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_snapshot import NOW, RUNNER  # noqa: E402

STEMS = "甲乙丙丁戊己庚辛壬癸"
DIGITS = "一二三四五六七八九十"
SURNAMES = "林陳黃張李王吳劉蔡楊許鄭謝郭洪曾邱廖賴周"
NO_PARTY = {"", "無", "無黨籍", "無黨籍及未經政黨推薦"}
POOL = {
    "交通": ["捷運路網要和公車轉乘一起規劃，讓通勤時間更穩定。", "路口人行空間會優先改善，學校與醫院周邊先做。", "我們提出每年盤點十處易壅塞路段，公開改善進度。", "公車班次依尖峰需求調整，偏鄉路線保留基本班次。"],
    "住宅": ["社宅興建要同時說明用地、財源與完工時程。", "租金補貼的申請文件會簡化，線上就能查進度。", "老屋更新先從結構安全評估開始，協助住戶整合意見。", "青年租屋媒合平台會納入房東稅務說明。"],
    "社福": ["長照據點要走路就到得了，並補足交通接送。", "托育名額依各區出生人口調整，公開候補人數。", "身心障礙者的復康巴士預約時段將延長。", "獨居長者關懷訪視改為固定排程，由社區共同參與。"],
    "環境": ["空污監測資料每小時公開，超標時主動通知學校。", "河岸步道改善會保留原有綠帶與棲地。", "公園樹木修剪前先公告範圍與理由。", "資源回收站延長開放時間，方便下班後使用。"],
    "教育": ["校園午餐會公布食材來源與每餐預算。", "學校老舊設備汰換依使用年限排序。", "課後照顧班增加晚間時段，減輕家長負擔。", "圖書館延長考季開放時間。"],
    "經濟": ["產業園區招商要同步公布用水與用電評估。", "小店家數位轉型補助採分階段撥款。", "市場改建期間提供臨時攤位與動線說明。", "青年創業貸款的審查時程會縮短。"],
    "治安": ["社區照明不足的巷弄列表公開，逐月改善。", "防詐騙宣導走進里民活動，提供即時查證管道。", "校園周邊巡邏時段依家長意見調整。", "交通違規熱點以改善設計為先，再搭配執法。"],
    "醫療": ["夜間門診服務先在醫療資源較少的區域試辦。", "公費疫苗預約系統整合到同一個入口。", "心理諮商補助延長服務次數，並保護個人資料。", "急診壅塞資訊即時公開，協助分流。"],
    "競選": ["今天在市場和大家聊了一個早上，謝謝每一個建議。", "競選總部本週開放參觀，歡迎帶著問題來討論。", "下午的座談會全程直播，也接受現場提問。", "感謝志工協助場地布置與路線引導。"],
    "體育": ["運動中心增設無障礙更衣空間。", "學校操場夜間開放時段由社區共同管理。", "基層球隊的訓練經費改為兩年一期。", "自行車道斷點會優先銜接。"],
    "文化觀光": ["老街活動的交通管制會提前兩週公告。", "地方文化館聯票讓一日行程更好安排。", "節慶活動結束後公布經費與人次。", "街頭表演場地申請改為線上登記。"],
    "兩岸外交": ["城市交流以青年、文化與防災經驗為主題。", "參訪行程與經費會在返國後公開。", "姊妹市合作聚焦公共運輸與淨零。", "國際會議的成果報告提供全文下載。"],
    "防災": ["淹水潛勢地圖依最新雨量資料更新。", "抽水站檢修紀錄每月公開。", "社區避難演練加入行動不便者的協助流程。", "防災士培訓名額依各里需求分配。"],
    "議會監督": ["預算書以圖表說明，讓民眾看懂每一筆支出。", "工程延宕案件逐案列出原因與負責單位。", "公聽會紀錄應在七天內上網。", "我們要求說明追加預算的必要性。"],
    "生活": ["早安，今天天氣很好，出門記得多喝水。", "祝福大家佳節平安，回家路上慢慢來。", "巷口的豆漿店還是熟悉的味道。", "週末和家人一起散步，聊聊這週的事。"],
    "城市治理與空間": ["行政流程改為單一窗口，案件進度可以線上查詢。", "公共空間改造先試辦，再依使用回饋調整。", "閒置館舍的活化方案會先徵詢附近居民。", "跨局處專案每季公布完成比例。"],
}
TITLES = ["推動時程與分期", "財源與預算", "適用對象與資格", "服務據點與設備", "資訊公開與監督", "跨單位協調", "民眾參與方式", "既有措施調整"]


KEY = secrets.token_hex(32)
UTC = dt.timezone.utc
PARTIES = [f"示例{s}黨" for s in STEMS[:6]]
PLATFORMS = ["facebook", "instagram", "threads", "youtube", "x", "website", "podcast"]
CITIES_WITHOUT_TOWNSHIPS = {"keelung", "hsinchu-city", "chiayi-city"}


def seeded(*parts: object) -> random.Random:
    return random.Random(hashlib.sha256("|".join(map(str, (KEY, *parts))).encode()).hexdigest())


def prose(rng: random.Random, topic: str, length: int, newline: bool = False) -> str:
    """Neutral sentences of about ``length`` characters."""
    pool = POOL.get(topic) or POOL["生活"]
    if length < 18:
        return rng.choice(pool).split("，")[0].rstrip("。")
    out: list[str] = []
    while sum(map(len, out)) < min(length, 600):
        out.append(rng.choice([s for s in pool if s not in out] or [s for p in POOL.values() for s in p if s not in out]))
    return ("\n\n" if newline else "").join("".join(out[i:i + 2]) for i in range(0, len(out), 2))


def shares(rng: random.Random, keys: list[str], spread: float = 0.7) -> dict[str, float]:
    return {k: rng.gammavariate(spread, 1) + 0.01 for k in keys}


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fields, restval="")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def pictures(root: Path) -> tuple[list[dict], list[str]]:
    from PIL import Image, ImageDraw
    tones = ["#8A86A0", "#7F8794", "#9A8C86", "#86927F", "#8F8398", "#7C8C90"]
    feed, faces = root / "feed-images", root / "source-avatars"
    feed.mkdir(parents=True, exist_ok=True)
    faces.mkdir(parents=True, exist_ok=True)
    posts, people = [], []
    for i, (w, h) in enumerate([(1200, 900), (900, 900), (720, 1280), (1280, 720), (960, 1200), (1200, 800)]):
        im = Image.new("RGB", (w, h), tones[i])
        d = ImageDraw.Draw(im)
        d.polygon([(0, h), (w * 0.35, h * 0.45), (w * 0.62, h)], fill="#D9D6E2")
        d.polygon([(w * 0.38, h), (w * 0.72, h * 0.3), (w, h * 0.8), (w, h)], fill="#C3BFD0")
        d.ellipse((w * 0.12, h * 0.12, w * 0.12 + w * 0.14, h * 0.12 + w * 0.14), fill="#F1F0F6")
        im.save(feed / f"sample-{i}.webp", quality=82)
        posts.append({"file": f"sample-{i}.webp", "aspect": round(w / h, 4)})
    for i, tone in enumerate(tones):
        im = Image.new("RGB", (320, 320), "#E4E2EC")
        d = ImageDraw.Draw(im)
        d.ellipse((105, 60, 215, 175), fill=tone)
        d.ellipse((50, 195, 270, 420), fill=tone)
        im.save(faces / f"face-{i}.webp", quality=85)
        people.append(f"face-{i}.webp")
    return posts, people


def person(rng: random.Random) -> str:
    return rng.choice(SURNAMES) + rng.choice(STEMS) + rng.choice(DIGITS)


def make_roster(stage: Path) -> dict[str, list[dict]]:
    """Ballot lists for every county; returns the mayoral race per county."""
    from elections.model import COUNTIES, MUNICIPALITIES
    root = stage / "data/elections/2026"
    shutil.rmtree(root, ignore_errors=True)
    stamp = (dt.datetime.fromisoformat(NOW) - dt.timedelta(days=4)).isoformat()
    rows, seats, races, issues = [], [], {}, []
    used: set[str] = set()
    gap = seeded("gap").choice([s for s, _, _ in COUNTIES if s not in MUNICIPALITIES | CITIES_WITHOUT_TOWNSHIPS | {"lienchiang"}])

    def add(rng, county, category, key, size, **place):
        members = []
        for number in range(1, size + 1):
            name = person(rng)
            while category.endswith("-mayor") and category != "township-mayor" and name in used:
                name = person(rng)
            used.add(name)
            members.append({"id": f"{county}-{category}-{key}-{number:02d}", "category": category, "county": county, "districtKey": key,
                            "number": number, "name": name, "party": rng.choice(PARTIES + ["無"] * 3),
                            "incumbent": "", "numberSource": "https://example.com/announcement.pdf",
                            "numberFetchedAt": stamp, "rosterSource": "https://example.com/roster", **place})
        if rng.random() < 0.6:
            rng.choice(members)["incumbent"] = "Y"
        rows.extend(members)
        return members

    for county, label, _ in COUNTIES:
        rng = seeded("roster", county)
        municipal = county in MUNICIPALITIES
        races[county] = add(rng, county, "municipal-mayor" if municipal else "county-mayor", "all",
                            6 if county == "taipei" else rng.randint(2, 6), district=label)
        council = "municipal-councilor" if municipal else "county-councilor"
        for d in range(1, rng.randint(4, 8)):
            size = rng.randint(4, 12)
            add(rng, county, council, f"d{d:02d}", size, district=f"第{d}選舉區")
            seats.append({"category": council, "district": f"{label}第{d}選舉區", "registered": size, "seats": max(1, size - rng.randint(1, 4))})
        unit, village = ("區", "里") if municipal or county in CITIES_WITHOUT_TOWNSHIPS else ("鄉", "村")
        for t in range(rng.randint(5, 9)):
            township, tkey = f"示例{STEMS[t]}{unit}", f"t{(t + 1) * 10:03d}"
            if unit == "鄉":
                add(rng, county, "township-mayor", tkey, rng.randint(1, 4), township=township, district=township)
            if county == gap:
                for category, size in (("township-rep", rng.randint(8, 20)), ("village-chief", rng.randint(20, 45))):
                    issues += [{"kind": "registered-without-number", "category": category, "county": county, "district": township,
                                "name": "", "status": "pending-source", "explanation": "", "evidence": "", "note": ""}] * size
                continue
            if unit == "鄉":
                for d in (1, 2):
                    size = rng.randint(3, 9)
                    add(rng, county, "township-rep", f"{tkey}-d{d:02d}", size, township=township, district=f"第{d}選舉區")
                    seats.append({"category": "township-rep", "district": f"{label}{township}第{d}選舉區", "registered": size, "seats": max(1, size - 2)})
            for v in range(rng.randint(6, 14)):
                name = f"{STEMS[v // 10]}{DIGITS[v % 10]}{village}"
                add(rng, county, "village-chief", f"{tkey}-v{v + 1:04d}", rng.randint(1, 3), township=township, district=name, village=name)
    fields = ["id", "category", "county", "township", "district", "districtKey", "village", "number", "name", "gender", "birthYear",
              "party", "incumbent", "numberSource", "numberFetchedAt", "rosterSource", "profileSource"]
    write_csv(root / "candidates.csv", fields, rows)
    names = {slug: label for slug, label, _ in COUNTIES}
    write_csv(root / "registered.csv", ["category", "district", "registeredOn", "name", "party", "note", "page", "source"],
              [{"category": r["category"], "district": names[c], "name": r["name"], "party": r["party"], "source": "https://example.com/roster"}
               for c, race in races.items() for r in race])
    write_csv(root / "registered-seats.csv", ["category", "district", "registered", "seats"], seats)
    totals = {}
    for r in rows:
        entry = totals.setdefault(r["category"], {"officialRegistered": 0, "districts": set()})
        entry["officialRegistered"] += 1
        entry["districts"].add((r["county"], r["districtKey"]))
    write_json(root / "reconciliation.json", {
        "generatedAt": stamp, "coverage": {"counties": len(COUNTIES), "missingRoutes": []}, "issues": issues, "sources": {},
        "totals": {c: {"officialRegistered": e["officialRegistered"], "officialQualified": e["officialRegistered"],
                       "officialSeats": len(e["districts"])} for c, e in totals.items()}})
    write_json(root / "sources.json", {"generatedAt": stamp, "sources": []})
    return races


def make_people(stage: Path, races: dict[str, list[dict]]) -> tuple[list[dict], list[dict], dict[str, int]]:
    """Tracked mayoral candidates, their accounts and how many posts each will have."""
    people, accounts, volume = [], [], {}
    for city, race in races.items():
        rng = seeded("tracked", city)
        size = {"taipei": 3, "lienchiang": 1, "taoyuan": 2}.get(city) or rng.randint(1, min(4, len(race)))
        for n, member in enumerate(rng.sample(race, size), 1):
            cid = f"sample-{city}-{n}"
            people.append({"candidate_id": cid, "name": member["name"], "city": city, "party": "" if member["party"] == "無" else member["party"]})
            # The first two pages used in states.mjs need a long and a very short timeline.
            tier = {"sample-taipei-1": "long", "sample-taipei-2": "middle", "sample-taipei-3": "few", "sample-lienchiang-1": "tiny"}.get(cid) \
                or rng.choice(["long", "middle", "middle", "few", "few", "tiny", "none"] if n > 1 else ["long", "middle", "middle", "few"])
            volume[cid] = rng.randint(*{"long": (420, 980), "middle": (60, 320), "few": (12, 29), "tiny": (1, 4), "none": (0, 0)}[tier])
            kinds = ["facebook"] + [p for p in PLATFORMS[1:] if rng.random() < {"instagram": .7, "threads": .6, "youtube": .5, "x": .3, "website": .4, "podcast": .1}[p]]
            kinds += [p for p in ("line_oa", "tiktok") if rng.random() < 0.25]
            if cid == "sample-taipei-1":
                kinds = ["website", "facebook", "facebook", "instagram", "threads", "youtube", "x", "line_oa", "instagram"]
            for i, platform in enumerate(kinds):
                nth = kinds[:i].count(platform)
                aid = f"{cid}-{platform}" + (f"-{nth + 1}" if nth else "")
                off = cid == "sample-taipei-1" and i == len(kinds) - 1 or rng.random() < 0.05 and i > 0
                accounts.append({"account_id": aid, "candidate_id": cid, "city": city, "platform": platform,
                                 "handle": aid.replace("sample-", "").replace("-", "."), "url": f"https://example.com/{aid}",
                                 "account_role": "personal" if nth else "campaign",
                                 "verification": "unverified" if off else rng.choice(["first_party", "first_party", "cross_ref"]),
                                 "evidence": "由競選官網頁首連結確認（示意資料）", "last_checked": "", "active": "false" if off else "true",
                                 "feed_url": "https://example.com/feed.xml" if platform == "podcast" else ""})
    write_csv(stage / "data/sources/candidates.csv", ["candidate_id", "name", "city", "party"], people)
    write_csv(stage / "data/sources/watchlist_accounts.csv", list(accounts[0]), accounts)
    return people, accounts, volume


def make_posts(stage: Path, people: list[dict], accounts: list[dict], volume: dict[str, int], images: list[dict]) -> dict[str, list[dict]]:
    import classify_context
    now, topics = dt.datetime.fromisoformat(NOW), [t for t in POOL if t != "城市治理與空間"]
    posts, cache, serial = {}, {}, 0
    for who in people:
        cid = who["candidate_id"]
        rng = seeded("posts", cid)
        usable = [a for a in accounts if a["candidate_id"] == cid and a["active"] == "true" and a["platform"] in PLATFORMS]
        mix, interest = shares(rng, [a["account_id"] for a in usable]), shares(rng, topics, 0.5)
        interest["競選"] += 0.8 * max(interest.values())
        platform_of = {a["account_id"]: a["platform"] for a in usable}
        # An invented rhythm: a level that drifts from week to week, plus preferred weekdays.
        level, days = 1.0, []
        week = [rng.uniform(0.3, 1.6) for _ in range(7)]
        for back in range(160):
            level = min(3.0, max(0.05, level * rng.uniform(0.75, 1.33)))
            days.append(level * week[back % 7])
        replies, rows = rng.uniform(0.01, 0.2), []
        for _ in range(volume[cid]):
            serial += 1
            back = rng.choices(range(160), days)[0]
            at = now - dt.timedelta(days=back, hours=rng.uniform(0.2, 15), minutes=rng.randrange(60))
            aid = rng.choices(list(mix), list(mix.values()))[0]
            platform = platform_of[aid]
            chosen = list(dict.fromkeys(rng.choices(topics, [interest[t] for t in topics], k=rng.choice([1, 1, 2, 2, 3]))))
            pid = f"{platform}:sample{serial:05d}"
            reply = rng.random() < replies
            length = rng.randint(8, 40) if platform == "youtube" else int(min(520, rng.lognormvariate(4.7, 0.8)))
            rows.append({
                "id": pid, "candidate_id": cid, "city": who["city"], "platform": platform, "source_id": aid, "media": [],
                "url": f"https://example.com/{pid.replace(':', '/')}", "posted_at": at.isoformat(), "fetched_at": now.isoformat(),
                "text": prose(rng, chosen[0], length, rng.random() < 0.5), "topics": chosen,
                "topic_scores": {t: round(rng.uniform(0.35, 0.95), 2) for t in chosen}, "agendaRelevance": round(rng.random(), 2),
                "postingIntent": {"type": "responsive" if reply else "self_initiated", "label": "回應他方觀點" if reply else "主動發文",
                                  "confidence": round(rng.uniform(0.6, 0.98), 2), "reason": "示意資料。"},
                "classification": {"method": "ai", "model": "sample-model", "rubricVersion": "sample", "classifiedAt": now.isoformat(),
                                   "inputHash": pid, "intentVerificationVersion": classify_context.INTENT_VERIFICATION_VERSION}})
            if rng.random() < 0.45:
                cache[pid] = rng.choice(images)
        posts[cid] = sorted(rows, key=lambda r: r["posted_at"])
    feeds = stage / "data/feeds"
    feeds.mkdir(parents=True, exist_ok=True)
    everything = sorted((r for rows in posts.values() for r in rows), key=lambda r: r["posted_at"])
    for name in ("social_candidates.jsonl", "social_feed_inbox.jsonl"):
        (feeds / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in everything), encoding="utf-8")
    names = {p["candidate_id"]: p["name"] for p in people}
    write_json(feeds / "source_profiles.json", {a["account_id"]: {"display_name": names[a["candidate_id"]]} for a in accounts})
    write_json(stage / "state/feed_image_cache.json", cache)
    return posts


def make_state(stage: Path, people: list[dict], accounts: list[dict], faces: list[str]) -> None:
    """Portraits and operating state: mostly healthy, a few failing sources."""
    now = dt.datetime.fromisoformat(NOW)
    face = {p["candidate_id"]: seeded("face", p["candidate_id"]).choice(faces) for p in people if seeded("has", p["candidate_id"]).random() < 0.8}
    write_json(stage / "state/source_avatar_cache.json", {a["account_id"]: {"file": face[a["candidate_id"]]} for a in accounts if a["candidate_id"] in face})
    entries, errors = {}, []
    for a in accounts:
        if a["platform"] in ("line_oa", "tiktok", "website") or a["active"] != "true":
            continue
        rng = seeded("state", a["account_id"])
        at = now - dt.timedelta(hours=rng.uniform(0.5, 5.5))
        entry = {"last_attempt_at": at.isoformat(), "last_success_at": at.isoformat(), "last_items": rng.randrange(1, 12),
                 "interval_hours": 12 if a["platform"] == "instagram" else 6, "consecutive_failures": 0}
        if rng.random() < 0.04:
            entry.update(last_success_at=(at - dt.timedelta(days=2)).isoformat(), last_error="request timed out",
                         last_error_at=at.isoformat(), consecutive_failures=rng.randrange(1, 5))
            errors.append({"recorded_at": at.isoformat(), "source_id": a["account_id"], "message": "request timed out"})
        entries[a["account_id"]] = entry
    write_json(stage / "state/social_fetch_state.json", {"version": 2, "sources": entries, "platforms": {}})
    (stage / "data/feeds/social_feed_errors.jsonl").write_text("".join(json.dumps(e) + "\n" for e in sorted(errors, key=lambda e: e["recorded_at"])))
    write_json(stage / "site/api/pipeline-runtime.json", {"status": "succeeded", "currentStep": "", "heartbeatAt": NOW, "startedAt": NOW, "steps": []})
    portraits = stage / "site/assets/comparison-avatars"
    shutil.rmtree(portraits, ignore_errors=True)
    portraits.mkdir(parents=True)
    for cid, file in face.items():
        shutil.copy2(stage / "site/assets/source-avatars" / file, portraits / f"{cid}.webp")


def make_comparisons(stage: Path, posts: dict[str, list[dict]]) -> None:
    import comparison_facets
    import comparison_races
    from build_issue_comparisons import TOPICS, split_source
    root = stage / "data/comparisons"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    until = dt.datetime.fromisoformat(NOW) - dt.timedelta(days=9)
    for city, city_name, _ in comparison_races.COUNTIES:
        rng = seeded("compare", city)
        roster = comparison_races.race_roster(city)
        sources: dict[str, dict] = {}
        for c in roster:
            for post in posts.get(c["id"], []):
                if dt.datetime.fromisoformat(post["posted_at"]) < until and rng.random() < 0.6:
                    sid = f"s{len(sources):05d}"
                    sources[sid] = {"id": sid, "candidateId": c["id"], "kind": "post", "platform": post["platform"], "postedAt": post["posted_at"],
                                    "fetchedAt": post["posted_at"], "text": "", "title": "", "headings": [], "alternatives": [], "clusterId": sid,
                                    "url": post["url"], "accountRole": "campaign", "verification": "first_party"}
        by_person = {c["id"]: [s for s in sources.values() if s["candidateId"] == c["id"]] for c in roster}
        speakers = [cid for cid, own in by_person.items() if own]
        claims, topics, compact = [], [], []

        def claim(cid: str, topic: str, extra: str = "") -> str:
            source = rng.choice(by_person[cid])
            quote = extra + prose(rng, topic, rng.randint(24, 110))
            source["text"] += ("\n" if source["text"] else "") + quote
            claims.append({"id": f"{city}c{len(claims):05d}", "candidateId": cid, "sourceId": source["id"], "topic": topic, "quote": quote,
                           "summary": prose(rng, topic, 40), "assertionType": rng.choice(["政策承諾", "政策承諾", "成果自述", "批評監督"]),
                           "subtopic": rng.choice(TITLES), "sourceHeading": "", "conditions": ""})
            return claims[-1]["id"]

        for topic, tid in TOPICS.items():
            questions = []
            for q in range(rng.randint(5, 26) if city == "taipei" else rng.randint(0, 5)) if speakers else ():
                rows = []
                for cid in rng.sample(speakers, rng.randint(1, len(speakers))):
                    # Somebody with a handful of posts cannot have a full programme.
                    if len(by_person[cid]) < 20 and rng.random() < 0.7 and speakers != [cid]:
                        continue
                    # One phrase that a single candidate uses, so a search can be checked against the selection.
                    only = "將試辦青年租金補助。" if (topic, cid) == ("住宅", "sample-taipei-2") else ""
                    rows.append({"candidateId": cid, "claimIds": [claim(cid, topic, only) for _ in range(rng.randint(1, 3))],
                                 "summary": prose(rng, topic, 48), "verified": True})
                if rows:
                    questions.append({"id": f"{tid}-{len(questions):03d}", "rows": rows, "claimIds": [i for r in rows for i in r["claimIds"]],
                                      "title": f"{topic}：{TITLES[len(questions) % len(TITLES)]}" + (f"（{len(questions) // len(TITLES) + 1}）" if len(questions) >= len(TITLES) else ""),
                                      "relation": "方向相近" if len(rows) > 1 else "尚無法比較", "summary": prose(rng, topic, 60), "summaryVerified": True})
            topics.append({"id": tid, "name": topic, "questions": questions, "briefFindings": []})
            parts = min(len(questions), 4 if len(questions) >= 20 else 2)
            facets = []
            for i in range(parts):
                members = questions[i::parts]
                refs: dict[str, list[str]] = {}
                for question in members:
                    for r in question["rows"]:
                        refs.setdefault(r["candidateId"], []).extend(r["claimIds"])
                ids = [question["id"] for question in members]
                facets.append({"id": comparison_facets.facet_id(tid, ids), "title": f"{topic}{TITLES[i]}", "questionIds": ids, "provenance": [],
                               "rows": [{"candidateId": cid, "verified": True, "highlights": [
                                   {"text": prose(rng, topic, rng.randint(30, 80)), "claimIds": [ref]} for ref in own[:rng.randint(1, 3)]]} for cid, own in refs.items()]})
            compact.append({"id": tid, "name": topic, "facets": facets})
        for s in sources.values():
            s["text"] = s["text"] or prose(rng, "生活", 40)
            s["title"] = s["text"][:24]
        stamp = until.isoformat()
        data = {"race": {"id": city, "name": city_name}, "candidates": roster, "sources": list(sources.values()), "claims": claims, "topics": topics,
                "limitations": [], "policyFailures": [], "sourceFailures": [], "analysisAt": stamp, "generatedAt": stamp, "manifestHash": "sample",
                "requestedModel": "sample", "rawSourceCount": len(sources), "extractionProvenance": [{"reviewed": [part["id"] for s in sources.values() for part in split_source(s)]}]}
        facets_file = {"version": 1, "snapshotHash": comparison_facets.snapshot_hash(data), "topics": compact}
        for name, value in ((city, data), (f"{city}-facets", facets_file)):
            (root / f"{name}.json.gz").write_bytes(gzip.compress(json.dumps(value, ensure_ascii=False).encode(), 1))


STATUS = """
import datetime as d, sys
sys.path.insert(0, 'scripts')
import build_status_page as m
m.probe_url = lambda *a, **k: {"ok": True, "statusCode": 200, "elapsedMs": 180}
m.apify_check = lambda: {"ok": True, "has_token": True, "should_run": False, "last_run_at": sys.argv[1], "month_spend_usd": 3.2,
                         "month_target_usd": 5, "estimated_run_cost_usd": 0.1, "interval_hours": 8, "next_eligible_at": sys.argv[1]}
raise SystemExit(m.main())
"""


def build_api(stage: Path) -> None:
    for script in ("build_social_sources", "build_public_data", "build_spectrum", "build_qualitative", "generate_rss_feeds", "build_election_data"):
        subprocess.run([sys.executable, "-c", RUNNER, NOW, f"scripts/{script}.py"], cwd=stage, check=True, stdout=subprocess.DEVNULL)
    (stage / "status_stub.py").write_text(STATUS)
    subprocess.run([sys.executable, "-c", RUNNER, NOW, "status_stub.py", NOW], cwd=stage, check=True, stdout=subprocess.DEVNULL)


def export(stage: Path, out: Path) -> None:
    shutil.rmtree(out, ignore_errors=True)
    for rel in ("data/sources/candidates.csv", "data/sources/watchlist_accounts.csv", "data/sources/policy_questions.json"):
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(stage / rel, out / rel)
    for rel in ("data/elections", "data/comparisons", "site/api", "site/feeds", "site/data/elections",
                "site/assets/feed-images", "site/assets/source-avatars", "site/assets/comparison-avatars"):
        shutil.copytree(stage / rel, out / rel)


def real_terms(src: Path) -> tuple[set[str], set[str], set[str]]:
    """Real names, parties and candidate IDs in the checkout, for the final check only."""
    def column(rel: str, key: str) -> set[str]:
        with (src / rel).open(encoding="utf-8-sig", newline="") as fh:
            return {(row.get(key) or "").strip() for row in csv.DictReader(fh)}
    files = ("data/sources/candidates.csv", "data/elections/2026/candidates.csv", "data/elections/2026/registered.csv")
    return (set().union(*(column(f, "name") for f in files)), set().union(*(column(f, "party") for f in files)),
            column(files[0], "candidate_id"))


def values(path: Path) -> set[str]:
    """Every distinct text value of a JSON, CSV or other text file, with JSON escapes resolved."""
    raw = path.read_bytes()
    text = (gzip.decompress(raw) if path.suffix == ".gz" else raw).decode("utf-8-sig")
    kind = path.with_suffix("").suffix if path.suffix == ".gz" else path.suffix
    found: set[str] = set()

    def walk(node) -> None:
        if isinstance(node, str):
            found.add(node)
        elif isinstance(node, dict):
            found.update(node)
            for item in node.values():
                walk(item)
        elif isinstance(node, list):
            for item in node:
                walk(item)
    if kind == ".json":
        walk(json.loads(text))
    elif kind == ".jsonl":
        for line in filter(None, text.split("\n")):
            walk(json.loads(line))
    elif kind == ".csv":
        for row in csv.reader(text.splitlines()):
            found.update(row)
    else:
        found.update(re.split(r"[<>\n]", text))
    return found


def leaks(root: Path, names: set[str], parties: set[str], cids: set[str]) -> list[str]:
    """Files that hold a real name, party or candidate ID. Names of three or more characters and
    parties of four or more are found anywhere in a text. Shorter ones are also ordinary words,
    so they only count when they stand alone between punctuation, as in "某甲（臺北）"."""
    names = {n for n in names if n}
    parties = {p for p in parties if p} - NO_PARTY
    whole = names | parties
    short = {n for n in names if len(n) == 2} | {p for p in parties if len(p) < 4}
    anywhere: dict[int, set[str]] = {}
    for name in [n for n in names if len(n) >= 3] + [p for p in parties if len(p) >= 4]:
        anywhere.setdefault(len(name), set()).add(name)
    ids = re.compile("|".join(sorted(map(re.escape, cids), key=len, reverse=True)))
    found = []
    checked: set[str] = set()   # most text repeats across files
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in {".json", ".jsonl", ".csv", ".xml", ".gz", ".txt", ".md", ".html"}:
            continue
        hits = set()
        for value in values(path):
            if value in checked:
                continue
            before = len(hits)
            if value.strip() in whole:
                hits.add(value.strip())
            hits.update(ids.findall(value))
            hits.update(short.intersection(re.split(r"[^\u3400-\u9fff]+", value)))
            for size, group in anywhere.items():
                hits.update(w for w in (value[i:i + size] for i in range(len(value) - size + 1)) if w in group)
            if len(hits) == before:
                checked.add(value)
        if hits:
            found.append(f"{path.relative_to(root)}: {len(hits)}")
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("src", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    src, out = args.src.resolve(), args.out.resolve()
    if src == out or src in out.parents:
        parser.error("OUT must be outside the checkout")
    stage = out / "stage"
    kept = False
    try:
        shutil.rmtree(stage, ignore_errors=True)
        (stage / "site/api").mkdir(parents=True)
        # Code and the generic questionnaire only; every other input is written below.
        shutil.copytree(src / "scripts", stage / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        (stage / "data/sources").mkdir(parents=True)
        shutil.copy2(src / "data/sources/policy_questions.json", stage / "data/sources/policy_questions.json")
        sys.path.insert(0, str(stage / "scripts"))
        images, faces = pictures(stage / "site/assets")
        people, accounts, volume = make_people(stage, make_roster(stage))
        posts = make_posts(stage, people, accounts, volume, images)
        make_state(stage, people, accounts, faces)
        make_comparisons(stage, posts)
        build_api(stage)
        export(stage, out / "full")
        for name in ("social_feed_inbox.jsonl", "social_candidates.jsonl"):
            (stage / "data/feeds" / name).write_text("")
        build_api(stage)
        export(stage, out / "empty")
        found = [line for name in ("full", "empty") for line in leaks(out / name, *real_terms(src))]
        if found:
            raise SystemExit("real names or IDs in the export, nothing kept (run again for new samples):\n" + "\n".join(found[:20]))
        kept = True
    finally:
        for folder in [stage] + ([] if kept else [out / "full", out / "empty"]):
            shutil.rmtree(folder, ignore_errors=True)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
