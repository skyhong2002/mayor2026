#!/usr/bin/env python3
"""Build the frozen, de-identified data fixture used for before/after screenshots.

  python3 docs/design-review/tools/make_fixture.py SRC OUT [--ref origin/data]

Reads post history from a local git ref (nothing is fetched) and keeps its
shape: counts, timestamps, platforms, topics, text lengths, layouts. Everything
that identifies a person is replaced: names, parties, candidate and account
IDs, handles, URLs, post text, quotes, summaries, titles, pictures and ballot numbers.
Counts and dates stay real, so somebody comparing them with the live site could still
recognise a busy account: use this for screenshots, do not publish the files. The result is
OUT/full and OUT/empty (same roster, zero posts); see build_snapshot.py.
Requires Pillow for the placeholder pictures.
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
from build_snapshot import NOW, RUNNER, SKIP  # noqa: E402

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


# This file is public: with a fixed seed anybody could recompute who a sample name stands for.
# The key lives only in memory, so every run gives different names. Build once, use it for both versions.
KEY = secrets.token_hex(32)


def seeded(*parts: object) -> random.Random:
    return random.Random(hashlib.sha256("|".join(map(str, (KEY, *parts))).encode()).hexdigest())


def prose(key: str, topic: str, length: int, newline: bool = False) -> str:
    """Neutral sentences of about ``length`` characters; same key → same text."""
    rng, pool = seeded("t", key), POOL.get(topic) or POOL["生活"]
    out: list[str] = []
    while sum(map(len, out)) < min(length, 600):
        out.append(rng.choice([s for s in pool if s not in out] or [s for p in POOL.values() for s in p if s not in out]))
    if length < 18:
        return (out or [pool[0]])[0].split("，")[0].rstrip("。")
    return ("\n\n" if newline else "").join("".join(out[i:i + 2]) for i in range(0, len(out), 2))


class Masker:
    def __init__(self, src: Path, posts: dict[str, int]):
        self.names: dict[str, str] = {}
        self.parties: dict[str, str] = {}
        self.used: set[str] = set()
        self.cids: dict[str, str] = {}
        self.raw_parties: set[str] = set()
        with (src / "data/sources/candidates.csv").open(encoding="utf-8-sig") as fh:
            per: dict[str, int] = {}
            # Busiest first, so the "-1" pages in states.mjs always show a full timeline.
            rows = sorted(csv.DictReader(fh), key=lambda r: -posts.get(r["candidate_id"], 0))
            for row in rows:
                per[row["city"]] = per.get(row["city"], 0) + 1
                self.cids[row["candidate_id"]] = f'sample-{row["city"]}-{per[row["city"]]}'
                self.name(row["name"])

    def cid(self, real: str) -> str:
        """Retired candidates stay in the watchlist and history without a roster row."""
        return self.cids.setdefault(real, f"sample-retired-{len(self.cids)}")

    def name(self, real: str) -> str:
        if real not in self.names:
            for n in range(10000):
                rng = seeded("n", real, n)
                fake = rng.choice(SURNAMES) + rng.choice(STEMS) + rng.choice(DIGITS)
                if fake not in self.used or len(self.used) >= 1500:
                    break
            self.used.add(fake)
            self.names[real] = fake
        return self.names[real]

    def party(self, real: str) -> str:
        from elections.model import party_short  # short and registered spellings are one party
        if (real or "").strip() in NO_PARTY:
            return real
        self.raw_parties.add(real)
        real = party_short(real)
        self.raw_parties.add(real)
        if real not in self.parties:
            i = len(self.parties)
            self.parties[real] = "示例" + (STEMS[i // 10 - 1] if i >= 10 else "") + STEMS[i % 10] + "黨"
        return self.parties[real]


def rewrite_csv(path: Path, change) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fields, rows = reader.fieldnames, list(reader)
    rows = [change(dict(r)) for r in rows]
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fields)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def shuffle_numbers(path: Path) -> None:
    """District + ballot number identify a person through the public roster, so the numbers
    (with record ID and incumbent mark) are dealt out again inside every district."""
    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        groups.setdefault((row["county"], row["category"], row["districtKey"], row["village"]), []).append(row)
    for key, members in groups.items():
        slots = [{k: m[k] for k in ("id", "number", "incumbent")} for m in members]
        # A rotation, not a shuffle: nobody may end up with their own number again.
        turn = seeded("ballot", *key).randrange(1, len(slots)) if len(slots) > 1 else 0
        slots = slots[turn:] + slots[:turn]
        for member, slot in zip(members, slots):
            member.update(slot)
        members.sort(key=lambda m: int(m["number"]))
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, list(rows[0]))
        writer.writeheader()
        writer.writerows(m for members in groups.values() for m in members)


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


def mask_comparisons(stage: Path, masker: Masker) -> None:
    import comparison_facets
    import comparison_races
    from build_issue_comparisons import split_source
    root = stage / "data/comparisons"
    (root / "website-sources.json").unlink()  # collection input with real sites; pages do not read it
    for path in sorted(root.glob("*.json.gz")):
        if path.name.endswith("-facets.json.gz"):
            continue
        city = path.name.split(".")[0]
        data = json.loads(gzip.decompress(path.read_bytes()))
        facet_path = root / f"{city}-facets.json.gz"
        compact = json.loads(gzip.decompress(facet_path.read_bytes()))
        roster = {c["name"]: c for c in comparison_races.race_roster(city)}
        ids = {}
        for c in data["candidates"]:
            new = roster[masker.name(c["name"])]
            ids[c["id"]] = new["id"]
            c.update({k: new[k] for k in c if k in new})
        quotes: dict[str, list[str]] = {}
        for c in data["claims"]:
            c["candidateId"] = ids[c["candidateId"]]
            c["quote"] = prose("q" + c["id"], c["topic"], len(c["quote"]))
            c["summary"] = prose("s" + c["id"], c["topic"], len(c["summary"]))
            c["subtopic"] = seeded(c["id"]).choice(TITLES)
            c["sourceHeading"] = c["conditions"] = ""
            quotes.setdefault(c["sourceId"], []).append(c["quote"])
        for s in data["sources"]:
            s["candidateId"] = ids[s["candidateId"]]
            s["text"] = "\n".join(quotes.get(s["id"]) or [prose(s["id"], "生活", 40)])
            s["title"], s["headings"], s["alternatives"] = s["text"][:24], [], []
            s["url"] = f'https://example.com/{s["platform"]}/{s["id"]}'
        data["extractionProvenance"] = [{"reviewed": [p["id"] for s in data["sources"] for p in split_source(s)]}]
        for key in ("citationRecovery", "retopicProvenance"):
            data.pop(key, None)
        for topic in data["topics"]:
            for f in topic.get("briefFindings") or []:
                f["text"] = prose(str(f["claimIds"]), topic["name"], len(f["text"]))
            for i, q in enumerate(topic["questions"]):
                q["title"] = f'{topic["name"]}：{TITLES[i % len(TITLES)]}' + (f"（{i // len(TITLES) + 1}）" if i >= len(TITLES) else "")
                if q.get("summary"):
                    q["summary"] = prose(q["id"], topic["name"], len(q["summary"]))
                for r in q["rows"]:
                    r["candidateId"] = ids[r["candidateId"]]
                    r["summary"] = prose(q["id"] + r["candidateId"], topic["name"], len(r.get("summary") or ""))
                    r.pop("verificationReason", None)
                q.pop("verification", None)
        for topic in compact["topics"]:
            for i, f in enumerate(topic["facets"]):
                f["title"] = f'{topic["name"]}{TITLES[i]}'
                for r in f["rows"]:
                    r["candidateId"] = ids[r["candidateId"]]
                    for n, p in enumerate(r["highlights"]):
                        p["text"] = prose(f'{f["id"]}{r["candidateId"]}{n}', topic["name"], len(p["text"]))
        compact["snapshotHash"] = comparison_facets.snapshot_hash(data)
        for target, value in ((path, data), (facet_path, compact)):
            target.write_bytes(gzip.compress(json.dumps(value, ensure_ascii=False).encode(), 1))


def mask_stage(stage: Path, src: Path, ref: str) -> Masker:
    history = subprocess.run(["git", "show", f"{ref}:data/feeds/social_candidates.jsonl"], cwd=src, check=True, capture_output=True).stdout
    posts: dict[str, int] = {}
    for line in filter(None, history.decode().split("\n")):
        cid = json.loads(line).get("candidate_id")
        posts[cid] = posts.get(cid, 0) + 1
    masker = Masker(src, posts)
    now = dt.datetime.fromisoformat(NOW)
    images, faces = pictures(stage / "site/assets")

    def candidate(r):
        return {**r, "candidate_id": masker.cids[r["candidate_id"]], "name": masker.name(r["name"]), "party": masker.party(r["party"])}
    rewrite_csv(stage / "data/sources/candidates.csv", candidate)
    accounts: dict[str, str] = {}

    def account(r):
        cid = masker.cid(r["candidate_id"])
        n = sum(1 for v in accounts.values() if v.startswith(f'{cid}-{r["platform"]}'))
        accounts[r["account_id"]] = aid = f'{cid}-{r["platform"]}' + (f"-{n + 1}" if n else "")
        handle = aid.replace("sample-", "").replace("-", ".")
        return {**r, "account_id": aid, "candidate_id": cid, "handle": handle, "url": f"https://example.com/{aid}",
                "evidence": "由競選官網頁首連結確認（示意資料）", "feed_url": "https://example.com/feed.xml" if r.get("feed_url") else ""}
    watch = rewrite_csv(stage / "data/sources/watchlist_accounts.csv", account)

    def ballot(r):
        return {**r, "name": masker.name(r["name"]), "party": masker.party(r["party"]),
                "birthYear": str(1955 + seeded(r["name"]).randrange(40)) if r.get("birthYear") else ""}
    ballots = stage / "data/elections/2026/candidates.csv"
    rewrite_csv(ballots, ballot)
    shuffle_numbers(ballots)
    registered = stage / "data/elections/2026/registered.csv"
    rows = rewrite_csv(registered, lambda r: {**r, "name": masker.name(r["name"]), "party": masker.party(r["party"]),
                                              "registeredOn": "", "page": "", "note": ""})
    # Row order lines up with the public file, so it is shuffled as well.
    seeded("registered").shuffle(rows)
    with registered.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report_path = stage / "data/elections/2026/reconciliation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    for issue in report.get("issues") or []:
        issue.update(name=masker.name(issue["name"]) if issue.get("name") else "", explanation="", evidence="", note="")
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    mask_comparisons(stage, masker)

    feeds = stage / "data/feeds"
    feeds.mkdir(parents=True, exist_ok=True)
    image_cache, post_ids = {}, {}
    for name in ("social_feed_inbox.jsonl", "social_candidates.jsonl"):
        raw = subprocess.run(["git", "show", f"{ref}:data/feeds/{name}"], cwd=src, check=True, capture_output=True).stdout
        out = []
        for line in filter(None, raw.decode().split("\n")):
            row = json.loads(line)
            if row.get("candidate_id") not in masker.cids or row.get("source_id") not in accounts:
                continue
            pid = post_ids.setdefault(row["id"], f'{row["platform"]}:sample{len(post_ids):05d}')
            topics = row.get("topics") or ["生活"]
            row.update(id=pid, candidate_id=masker.cids[row["candidate_id"]], source_id=accounts[row["source_id"]],
                       url=f"https://example.com/{pid.replace(':', '/')}",
                       text=prose(pid, topics[0], len(row.get("text") or ""), "\n" in (row.get("text") or "")))
            if row.get("media"):
                image_cache[pid] = images[seeded("i", pid).randrange(len(images))]
                row["media"] = []
            if isinstance(row.get("postingIntent"), dict):
                row["postingIntent"]["reason"] = "示意資料：依貼文內容判斷。"
            out.append(json.dumps(row, ensure_ascii=False))
        (feeds / name).write_text("\n".join(out) + "\n", encoding="utf-8")
    people = {r["candidate_id"]: r["name"] for r in csv.DictReader((stage / "data/sources/candidates.csv").open(encoding="utf-8"))}
    (feeds / "source_profiles.json").write_text(json.dumps(
        {a["account_id"]: {"display_name": people[a["candidate_id"]]} for a in watch if a["candidate_id"] in people}, ensure_ascii=False), encoding="utf-8")

    # Deterministic operating state: mostly healthy, a few failing or late sources.
    state = stage / "state"
    state.mkdir(exist_ok=True)
    face = {cid: faces[seeded("f", cid).randrange(len(faces))] for cid in people}
    with_face = {cid for cid in people if seeded("has", cid).random() < 0.8}
    (state / "source_avatar_cache.json").write_text(json.dumps(
        {a["account_id"]: {"file": face[a["candidate_id"]]} for a in watch if a["candidate_id"] in with_face}))
    (state / "feed_image_cache.json").write_text(json.dumps(image_cache))
    entries, errors = {}, []
    for a in watch:
        # Not fetched here: website adapters are looked up by the real candidate ID, which is masked.
        if a["platform"] in ("line_oa", "line_openchat", "tiktok", "website") or a.get("active") != "true":
            continue
        rng = seeded("s", a["account_id"])
        at = now - dt.timedelta(hours=rng.uniform(0.5, 5.5))
        entry = {"last_attempt_at": at.isoformat(), "last_success_at": at.isoformat(), "last_items": rng.randrange(1, 12),
                 "interval_hours": 12 if a["platform"] == "instagram" else 6, "consecutive_failures": 0}
        if rng.random() < 0.04:
            entry.update(last_success_at=(at - dt.timedelta(days=2)).isoformat(), last_error="request timed out",
                         last_error_at=at.isoformat(), consecutive_failures=rng.randrange(1, 5))
            errors.append({"recorded_at": at.isoformat(), "source_id": a["account_id"], "message": "request timed out"})
        entries[a["account_id"]] = entry
    (state / "social_fetch_state.json").write_text(json.dumps({"version": 2, "sources": entries, "platforms": {}}))
    (feeds / "social_feed_errors.jsonl").write_text("".join(json.dumps(e) + "\n" for e in sorted(errors, key=lambda e: e["recorded_at"])))
    api = stage / "site/api"
    api.mkdir(parents=True, exist_ok=True)
    (api / "pipeline-runtime.json").write_text(json.dumps({"status": "succeeded", "currentStep": "", "heartbeatAt": NOW, "startedAt": NOW, "steps": []}))
    portraits = stage / "site/assets/comparison-avatars"
    shutil.rmtree(portraits, ignore_errors=True)
    portraits.mkdir()
    for cid in with_face:
        shutil.copy2(stage / "site/assets/source-avatars" / face[cid], portraits / f"{cid}.webp")
    return masker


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
    # Named files only: the other source files (raw announcements, research notes) are full of real names.
    for rel in ("data/sources/candidates.csv", "data/sources/watchlist_accounts.csv", "data/sources/policy_questions.json",
                "data/elections/2026/candidates.csv", "data/elections/2026/registered.csv",
                "data/elections/2026/reconciliation.json", "data/elections/2026/sources.json"):
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(stage / rel, out / rel)
    for rel in ("data/comparisons", "site/api", "site/feeds", "site/data/elections",
                "site/assets/feed-images", "site/assets/source-avatars", "site/assets/comparison-avatars"):
        shutil.copytree(stage / rel, out / rel)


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


def leaks(root: Path, masker: Masker) -> list[str]:
    """Files that still hold a real name, candidate ID or party. Names of three or more characters
    and parties of four or more are found anywhere in a text. Shorter ones are also ordinary words,
    so they only count when they stand alone between punctuation, as in "某甲（臺北）"."""
    fake = set(masker.names.values())
    names = {n for n in masker.names if n.strip()} - fake
    parties = {p for p in masker.raw_parties if p.strip()} - NO_PARTY
    whole = names | parties
    short = {n for n in names if len(n) == 2} | {p for p in parties if len(p) < 4}
    anywhere: dict[int, set[str]] = {}
    for name in [n for n in names if len(n) >= 3] + [p for p in parties if len(p) >= 4]:
        anywhere.setdefault(len(name), set()).add(name)
    ids = re.compile("|".join(sorted(map(re.escape, masker.cids), key=len, reverse=True)))
    found = []
    checked: set[str] = set()   # most text repeats across files
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in {".json", ".jsonl", ".csv", ".xml", ".gz", ".txt", ".md", ".html"}:
            continue
        hits = set()
        for value in values(path):
            if value.strip() in whole:
                hits.add(value.strip())
            if value in checked:
                continue
            before = len(hits)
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
    parser.add_argument("--ref", default="origin/data")
    args = parser.parse_args()
    src, out = args.src.resolve(), args.out.resolve()
    if src == out or src in out.parents:
        parser.error("OUT must be outside the checkout: it holds real data while it is being built")
    stage = out / "stage"
    kept = False
    try:
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        for item in src.iterdir():
            if item.name not in SKIP and item.name != ".env":
                (shutil.copytree if item.is_dir() else shutil.copy2)(item, stage / item.name)
        shutil.copytree(src / "site/assets", stage / "site/assets", ignore=shutil.ignore_patterns("feed-images", "source-avatars"))
        sys.path.insert(0, str(stage / "scripts"))
        masker = mask_stage(stage, src, args.ref)
        build_api(stage)
        export(stage, out / "full")
        for name in ("social_feed_inbox.jsonl", "social_candidates.jsonl"):
            (stage / "data/feeds" / name).write_text("")
        build_api(stage)
        export(stage, out / "empty")
        found = leaks(out / "full", masker) + leaks(out / "empty", masker)
        if found:
            raise SystemExit("real names or IDs left in the export, nothing kept:\n" + "\n".join(found[:20]))
        kept = True
    finally:
        # Whatever went wrong (full disk, Ctrl-C, a leak), no real or unchecked data stays behind.
        for folder in [stage] + ([] if kept else [out / "full", out / "empty"]):
            shutil.rmtree(folder, ignore_errors=True)
    # Names to look for when checking that nothing leaked; never commit this file.
    (out / "real-names.json").write_text(json.dumps({"ids": masker.cids, "names": masker.names, "parties": masker.parties}, ensure_ascii=False))
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
