"""Task-first navigation, comparison coverage disclosure and cross-page links."""
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from home_fixture import HomeData, build_fixture
from render import comparison, shell as S
from test_issue_comparisons import fixture

ASSETS = Path(__file__).resolve().parents[1] / "site" / "assets"


class NavigationTests(unittest.TestCase):
    def test_phone_tabs_put_roster_and_comparison_first(self):
        self.assertEqual([i["id"] for i in S.nav_items if i["tab"]], ["home", "elections", "comparison", "spectrum"])

    def test_more_menu_names_the_current_page_when_it_has_no_tab(self):
        self.assertIn('aria-label="更多，目前位於帳號來源"', S.render_nav("source-detail"))
        self.assertIn('aria-label="更多，目前位於資料狀態"', S.render_nav("status"))
        self.assertNotIn("data-current-section", S.render_nav("elections"))

    def test_roster_link_needs_a_built_mayoral_list(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(S, "SITE_ROOT", Path(tmp)):
            self.assertEqual(S.mayor_roster_path("taipei"), "")
            S.write_text("api/elections/2026/index.json", json.dumps({"counties": [
                {"id": "taipei", "count": 6, "categories": {"municipal-mayor": 6}},
                {"id": "yilan", "count": 9, "categories": {"county-councilor": 9}},
                {"id": "hualien", "count": 0, "categories": {}}]}))
            self.assertEqual(S.mayor_roster_path("taipei"), "/elections/taipei/municipal-mayor/")
            self.assertEqual(S.mayor_roster_path("yilan"), "")
            self.assertEqual(S.mayor_roster_path("hualien"), "")
            self.assertEqual(S.mayor_roster_path("../etc"), "")


class DownloadHelpTests(unittest.TestCase):
    def test_archived_downloads_only_advertise_static_files(self):
        from render import apidocs, directory
        data = HomeData(per_city=1)
        data.sources = data.cities = []
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(S, "SITE_ROOT", Path(tmp)):
            for archived in (False, True):
                if archived:
                    S.write_text("api/pipeline-runtime.json", '{"status":"archived"}')
                for path, render in (("feeds", directory.render_feeds), ("about", directory.render_about),
                                     ("api", apidocs.render)):
                    with self.subTest(path=path, archived=archived):
                        render(data)
                        html = (Path(tmp) / path / "index.html").read_text()
                        dynamic_help = {"feeds": ("匯入或更新時發布", "每次資料更新時重新產生", "?limit=100"),
                                        "about": ("定期清除", "可用 <code>limit</code>"),
                                        "api": ("60 天後移除", "每 6 小時", "?limit=5")}
                        for phrase in dynamic_help[path]:
                            self.assertEqual(phrase in html, not archived, phrase)
                        if archived:
                            self.assertIn("封存", html)
                            self.assertIn("自行篩選", html)
                            if path == "feeds":
                                self.assertIn("封存前各縣市", html)
                                self.assertIn('href="/feeds/elections-2026.xml"', html)
                            if path == "api":
                                self.assertIn('href="/api/latest.json"', html)
                                self.assertIn("posts.slice", html)
                                self.assertIn('id="license"', html)


class HomeOrientationTests(unittest.TestCase):
    def test_home_states_its_purpose_and_links_both_main_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = HomeData()
            county = {"id": "yilan-fixture", "city": "yilan", "name": "宜蘭測試候選人", "party": "", "avatarUrl": None}
            data.candidates.append(county)
            data.by_id[county["id"]] = county
            data.posts[county["id"]] = []
            html = build_fixture(Path(tmp), data).read_text()
        self.assertIn("<h1>縣市長候選人官方發文</h1>", html)
        tasks = html[html.index('class="home-tasks"'):html.index("</header>", html.index('class="home-tasks"'))]
        self.assertIn('href="/elections/"', tasks)
        self.assertIn('href="/compare/"', tasks)
        self.assertIn('<option value="city:yilan">宜蘭縣</option>', html)
        # A bare number on a portrait would read as a ballot number.
        self.assertNotIn("story-badge", html)
        self.assertNotIn('data-mcol="city:yilan"', html)


    def test_missing_data_is_not_blamed_on_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = build_fixture(Path(tmp), HomeData(per_city=0)).read_text()
        self.assertIn("目前沒有可以顯示的貼文", html)
        self.assertIn("不代表候選人沒有發文", html)
        self.assertNotIn("候選人發文後會出現在這裡", html)


class ComparisonCoverageTests(unittest.TestCase):
    def render(self, data, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            comparison.render_review(data, Path(tmp), **kwargs)
            avatars = [p.read_text() for p in Path(tmp).rglob("comparison-avatars/*.svg")]
            return (Path(tmp) / "compare/taipei/index.html").read_text(), avatars

    def test_hidden_candidates_are_disclosed(self):
        data = fixture()
        sourced = {s["candidateId"] for s in data["sources"]}
        missing = len(data["candidates"]) - len(sourced)
        self.assertGreater(missing, 0)
        html, _ = self.render(data)
        self.assertIn(f"{missing} 位尚未取得可引用的公開來源", html)
        self.assertIn("這不代表沒有政見", html)
        self.assertIn("表中重點是 AI 摘要，不是候選人原話", html)
        self.assertIn(f"{len(sourced)} / {len(data['candidates'])}", html)

    def test_everyone_is_listed_when_nobody_has_sources(self):
        candidates = [{"id": "a"}, {"id": "b"}]
        self.assertEqual(comparison.listed_ids(candidates, comparison.Counter()), {"a", "b"})
        self.assertEqual(comparison.listed_ids(candidates, comparison.Counter({"b": 1})), {"b"})

    def test_phone_picker_links_only_to_tracked_feeds(self):
        html, _ = self.render(fixture(), review=False, tracked={"c1"})
        picker = html.split('id="selected-candidate-count"', 1)[1].split("</fieldset>", 1)[0]
        self.assertIn('href="/taipei/c1/"', picker)
        self.assertNotIn('href="/taipei/c2/"', picker)
        self.assertTrue(all("<a " not in label for label in re.findall(r"<label>(.*?)</label>", picker)))

    def test_map_labels_are_painted_above_every_region(self):
        with tempfile.TemporaryDirectory() as tmp:
            comparison.render_hub([], Path(tmp))
            html = (Path(tmp) / "compare/index.html").read_text()
        self.assertEqual(html.count('<text data-county="'), 22)
        self.assertGreater(html.index('<text data-county="'), html.rindex('class="taiwan-map-region"'))

    def test_only_tracked_candidates_link_to_a_post_page(self):
        html, _ = self.render(fixture(), tracked={"c1"})
        self.assertIn("/taipei/c1/", html)
        self.assertNotIn("/taipei/c2/", html)

    def test_fallback_portraits_share_one_neutral_colour(self):
        _, avatars = self.render(fixture())
        self.assertGreater(len(avatars), 1)
        fills = {tuple(re.findall(r'fill="(#[0-9A-F]+)"', svg)) for svg in avatars}
        self.assertEqual(fills, {("#E4E2EC", "#47455A")})
        self.assertFalse(any("hsl(" in svg for svg in avatars))


class StatusSummaryTests(unittest.TestCase):
    def summary(self, components, rows=()):
        from render import status
        return status._issue_summary({"components": components, "watchSources": {"platformRows": list(rows)}})

    def test_failed_schedule_is_never_called_normal(self):
        text = self.summary([{"id": "pipeline", "name": "主排程與輸出", "status": "degraded"}],
                            [{"platform": "facebook", "currentErrors": 1, "status": "degraded"}])
        self.assertNotIn("正常更新", text)
        self.assertIn("Facebook 1 個帳號抓取失敗", text)

    def test_service_and_overdue_problems_are_kept(self):
        text = self.summary([{"id": "rsshub", "name": "RSSHub 服務", "status": "degraded"}],
                            [{"platform": "threads", "currentErrors": 0, "status": "degraded"}])
        self.assertIn("資料有正常更新", text)
        self.assertIn("RSSHub 服務", text)
        self.assertIn("Threads 有帳號逾期或暫停", text)
        self.assertEqual(self.summary([{"id": "pipeline", "name": "x", "status": "ok"}]), "")

    def test_account_error_does_not_mask_an_independent_service_failure(self):
        text = self.summary([{"id": "facebook-apify", "name": "Facebook Apify", "status": "degraded"}],
                            [{"platform": "instagram", "currentErrors": 1, "status": "degraded"}])
        self.assertIn("Facebook Apify", text)
        self.assertIn("Instagram 1 個帳號抓取失敗", text)


class BallotNumberTests(unittest.TestCase):
    def test_number_comes_from_the_announced_roster_only(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(S, "SITE_ROOT", Path(tmp)):
            self.assertIsNone(S.mayor_ballot("taipei", "a"))
            S.write_text("api/elections/2026/index.json", json.dumps({"counties": [
                {"id": "taipei", "count": 2, "categories": {"municipal-mayor": 2}}]}))
            S.write_text("api/elections/2026/taipei.json", json.dumps({"categories": [{"id": "municipal-mayor", "groups": [{"districts": [
                {"candidates": [{"number": 3, "trackedFeed": "/taipei/a/", "url": "/elections/taipei/municipal-mayor/#all-3"}, {"number": 4}]}]}]}]}))
            self.assertEqual(S.mayor_ballot("taipei", "a"), (3, "/elections/taipei/municipal-mayor/#all-3"))
            self.assertIsNone(S.mayor_ballot("taipei", "someone-else"))


class SourceReasonTests(unittest.TestCase):
    def test_kept_posts_are_only_mentioned_when_there_are_some(self):
        reason = "尚無此官網的文章解析器"
        self.assertEqual(S.plain_reason(reason), "本站目前無法自動讀取這個官網")
        self.assertIn("先前收錄的 12 則仍保留", S.plain_reason(reason, 12))
        self.assertEqual(S.plain_reason("其他原因", 3), "其他原因")


class FixturePrivacyTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docs/design-review/tools"))
        import make_fixture
        self.tool = make_fixture

    def test_leftover_real_names_and_ids_are_found(self):
        real = ({"真實姓名", "甲乙"}, {"真實政黨", "無"}, {"real-person"})
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.json").write_text('{"name": "林甲一", "id": "sample-taipei-1"}')
            self.assertEqual(self.tool.leaks(Path(tmp), *real), [])
            (Path(tmp) / "b.csv").write_text("id,name\n1,真實姓名\n")
            (Path(tmp) / "c.xml").write_text("<link>/taipei/real-person/</link>")
            (Path(tmp) / "d.json").write_text(json.dumps({"text": "候選人真實姓名表示"}))  # escaped, inside a sentence
            (Path(tmp) / "e.csv").write_text("name\n甲乙\n")
            (Path(tmp) / "f.json").write_text('["真實政黨"]')
            (Path(tmp) / "h.xml").write_text("<title>甲乙（某市）貼文更新</title>")
            (Path(tmp) / "g.json").write_text('["天干有甲乙丙丁"]')  # a two-character name inside a word is no hit
            self.assertEqual([line[0] for line in self.tool.leaks(Path(tmp), *real)], ["b", "c", "d", "e", "f", "h"])

    def test_sample_names_cannot_be_recomputed_from_the_public_code(self):
        first = [self.tool.seeded("n", "某人", i).random() for i in range(3)]
        with mock.patch.object(self.tool, "KEY", "another run"):
            self.assertNotEqual(first, [self.tool.seeded("n", "某人", i).random() for i in range(3)])

    def test_people_and_quantities_come_from_the_key_alone(self):
        def build(key):
            opened = []
            real_open = Path.open
            def spy(path, *args, **kwargs):
                opened.append(Path(path))
                return real_open(path, *args, **kwargs)
            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(self.tool, "KEY", key), mock.patch.object(Path, "open", spy):
                stage = Path(tmp)
                people, accounts, volume = self.tool.make_people(stage, self.tool.make_roster(stage))
                posts = self.tool.make_posts(stage, people, accounts, volume, [{"file": "p.webp"}])
                self.assertTrue(all(stage in path.parents for path in opened))   # no research data is read
            return {p["name"] for p in people}, volume, [r["posted_at"] for r in posts["sample-taipei-1"]]
        first, again, other = build("a"), build("a"), build("b")
        self.assertEqual(first, again)
        for one, two in zip(first, other):
            self.assertNotEqual(one, two)
        self.assertGreater(first[1]["sample-taipei-1"], first[1]["sample-lienchiang-1"])

    def test_output_inside_the_checkout_is_refused(self):
        root = Path(__file__).resolve().parents[1]
        with mock.patch.object(sys, "argv", ["make_fixture.py", str(root), str(root / "site" / "fixture")]), \
                mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            self.tool.main()
        self.assertFalse((root / "site" / "fixture").exists())


class RosterGapTests(unittest.TestCase):
    def test_missing_races_are_named_per_county(self):
        from render import elections
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(S, "SITE_ROOT", Path(tmp)):
            S.write_text("api/elections/2026/index.json", json.dumps({"categories": [{"id": "village-chief", "label": "村（里）長"}]}))
            S.write_text("api/elections/2026/reconciliation.json", json.dumps({"issues": [
                {"status": "pending-source", "county": "nantou", "category": "village-chief"},
                {"status": "explained", "county": "nantou", "category": "village-chief"},
                {"status": "pending-source", "county": "taipei", "category": "village-chief"}]}))
            self.assertEqual(elections._pending("nantou"), {"村里長": 1})
            self.assertEqual(elections._pending("yilan"), {})


class SmallSampleTests(unittest.TestCase):
    def test_few_posts_are_listed_apart_without_changing_the_share(self):
        from render import spectrum
        cands = [{"id": "big", "name": "甲", "city": "taipei", "party": "", "postCount": 200},
                 {"id": "tiny", "name": "乙", "city": "yilan", "party": "", "postCount": 3}]
        posts = [{"id": f"b{i}", "candidateId": "big", "topics": ["住宅"], "text": "甲", "postedAt": "2026-11-01T00:00:00Z"} for i in range(12)]
        posts.append({"id": "t", "candidateId": "tiny", "topics": ["住宅"], "text": "乙", "postedAt": "2026-11-01T00:00:00Z"})
        stats = {"big": {"all": 100.0, "noLife": 100.0, "topics": {"住宅": {"self_initiated": 10.0, "responsive": 0.0}}},
                 "tiny": {"all": 2.0, "noLife": 2.0, "topics": {"住宅": {"self_initiated": 1.0, "responsive": 0.0}}}}
        data = mock.Mock(candidates=cands, topic_details={}, generated_at=S.parse_ts("2026-11-02T00:00:00Z"))
        data.post_ctx.return_value = {"by_id": {c["id"]: c for c in cands}}
        with mock.patch.object(S, "write_page") as page, mock.patch.object(S, "write_text"):
            spectrum.render_topic(data, "住宅", stats, posts)
        html = page.call_args.args[1]
        group = html.index("topic-rank-fewgroup")
        self.assertLess(html.index('data-candidate="big"'), group)
        self.assertGreater(html.index('<li class="topic-rank is-few" data-candidate="tiny"'), group)
        self.assertIn("50.0%", html[group:group + 1500])

    def test_equal_printed_percentages_share_a_colour(self):
        from render import spectrum
        self.assertEqual(spectrum.seq_step(0.0999), spectrum.seq_step(0.1001))


class ComparisonSearchTests(unittest.TestCase):
    def test_words_are_searchable_only_in_the_cell_of_who_said_them(self):
        people = [{"id": "a", "name": "甲", "number": 1, "party": "無"}, {"id": "b", "name": "乙", "number": 2, "party": "無"}]
        claims = {"c": {"id": "c", "sourceId": "s", "assertionType": "政策承諾", "quote": "擴大租金補助", "subtopic": "租金", "sourceHeading": "", "summary": "", "conditions": ""}}
        question = {"id": "q", "title": "居住", "rows": [{"candidateId": "b", "claimIds": ["c"], "summary": "擴大租金補助。", "verified": True}]}
        facet = {"id": "f", "title": "居住支持", "questionIds": ["q"], "rows": [{"candidateId": "b", "highlights": [{"text": "擴大租金補助", "claimIds": ["c"]}]}]}
        counts = comparison.Counter({"a": 1, "b": 1})
        with mock.patch.object(comparison, "evidence", return_value=""):
            pages = [comparison.render_question(question, people, claims, {"s": {}}, counts),
                     comparison.render_facet(facet, {"q": question}, people, claims, {"s": {}}, counts, "住宅")]
        for html in pages:
            row = re.search(r'<tr class="comparison-question[^>]*>', html).group(0)
            self.assertIn("居住", row)
            self.assertNotIn("租金補助", row)
            self.assertNotIn("data-search", re.search(r'<td[^>]*data-candidate="a"[^>]*>', html).group(0))
            cell = re.search(r'<td[^>]*data-candidate="b"[^>]*>', html).group(0)
            self.assertRegex(cell, r'data-search="乙 [^"]*租金補助')


class ClientContractTests(unittest.TestCase):
    def test_spectrum_keeps_official_county_names_and_snapshot_time(self):
        script = (ASSETS / "pages/spectrum.js").read_text()
        self.assertIn("return MO.CITY_LABELS[id] || id;", script)
        self.assertIn("boot.snapshotAt", script)

    def test_phone_filter_rows_cannot_grow_past_the_screen(self):
        css = (ASSETS / "styles.css").read_text()
        rule = re.search(r"\.filter-row \.chips \{([^}]*)\}", css).group(1)
        self.assertIn("max-width: 100%", rule)
        self.assertRegex(css, r"\.table-wrap \{ position: relative;")

    def test_blank_lines_collapse_identically_on_server_and_client(self):
        self.assertEqual(S.format_post_text("甲\n\n乙\n丙"), '甲<br class="br-gap"><br>乙<br>丙')
        self.assertIn("""replace(/\\n\\n/g, '<br class="br-gap"><br>')""", (ASSETS / "shell.js").read_text())

    def test_comparison_text_never_drops_below_thirteen_pixels(self):
        css = (ASSETS / "pages/comparison.css").read_text()
        rules = [line for line in css.splitlines() if "taiwan-map-label" not in line]
        sizes = [float(v) for v in re.findall(r"font-size:\s*([\d.]+)px", "\n".join(rules))]
        sizes += [float(v) * 16 for v in re.findall(r"font-size:\s*([\d.]+)rem", "\n".join(rules))]
        self.assertGreaterEqual(min(sizes), 13)
        self.assertIn(".comparison-table-scroll{position:relative}", css)


if __name__ == "__main__":
    unittest.main()
