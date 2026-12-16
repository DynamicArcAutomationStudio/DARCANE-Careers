"""Tests for release 2: Phenom and Radancy readers, entity/locale cleanups, quiet-site tier, retired URLs, POST jsonapi."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_pipeline import make_workspace  # noqa: E402


class R:
    def __init__(self, d): self.d = d
    @property
    def content(self): return self.text.encode()
    def json(self): return self.d
    @property
    def text(self): return self.d if isinstance(self.d, str) else json.dumps(self.d)


class TestCleanups(unittest.TestCase):
    def test_title_entities_decoded(self):
        import adapters as A
        self.assertEqual(A.job("1", "Cloud, Infrastructure &amp; Workplace Manager")["title"],
                         "Cloud, Infrastructure & Workplace Manager")

    def test_locale_duplicates_collapse(self):
        import adapters as A
        mk = lambda u, t="Service Delivery Manager": A.job(u, t, url=u)
        jobs = [mk("https://x.com/cn/zh/job/1/a"), mk("https://x.com/global/en/job/2/a"), mk("https://x.com/fr/fr/job/3/a")]
        out = A.dedupe_locales(jobs)
        self.assertEqual(len(out), 1)
        self.assertIn("/global/en/", out[0]["url"])
        # same title, same locale (different cities) must both stay
        two = [mk("https://x.com/mea/en/job/1/a", "IT Operations Manager"), mk("https://x.com/mea/en/job/2/a", "IT Operations Manager")]
        self.assertEqual(len(A.dedupe_locales(two)), 2)
        # no locale prefix: untouched
        self.assertEqual(len(A.dedupe_locales([mk("https://x.com/job/1"), mk("https://x.com/job/2")])), 2)


class TestPhenom(unittest.TestCase):
    def _jobs(self, a, b):
        return [{"jobSeqNo": f"ACME{i}", "title": f"IT Operations Manager {i}", "location": "Austin, Texas, United States",
                 "category": "IT", "postedDate": "2026-12-01T00:00:00.000+0000", "descriptionTeaser": "Run &amp; improve ops"} for i in range(a, b)]

    def test_phenom_pages_and_fields(self):
        import adapters as A
        first = self._jobs(0, 2)
        page = ('<html><script>var x=1; phApp.ddo = ' + json.dumps({"eagerLoadRefineSearch": {"totalHits": 5, "data": {"jobs": first}}})
                + ';</script><script>{"refNum":"ACMEUS","pageId":"page11"}</script></html>')
        posts = []

        class H:
            def get(self, url, **kw):
                assert url == "https://careers.acme.example.com/us/en/search-results", url
                return R(page)

            def post(self, url, **kw):
                posts.append(kw["json"])
                n = kw["json"]["from"]
                return R({"refineSearch": {"totalHits": 5, "data": {"jobs": TestPhenom._jobs(None, n, min(n + 2, 5))}}})
        p = A._phenom_params("https://careers.acme.example.com/us/en")
        self.assertEqual((p["cc"], p["lang"]), ("us", "en"))
        out, auth = A.phenom_list(H(), p, {"max_jobs_per_site": 100})
        self.assertEqual([j["ext_id"] for j in out], [f"ACME{i}" for i in range(5)])
        self.assertTrue(auth)
        self.assertEqual(posts[0]["refNum"], "ACMEUS")
        self.assertEqual(posts[0]["pageId"], "page11")
        self.assertEqual(posts[0]["from"], 2)
        self.assertEqual(out[0]["url"], "https://careers.acme.example.com/us/en/job/ACME0/IT-Operations-Manager-0")
        self.assertEqual(out[0]["posted"], "2026-12-01")
        self.assertIn("Run & improve", out[0]["description"])

    def test_phenom_global_locale_and_detect(self):
        import adapters as A
        self.assertEqual(A._phenom_params("https://careers.roche.com/global/en/search-results")["cc"], "global")
        ats, p = A.detect(None, "https://x.example.com/us/en", "phenom")
        self.assertEqual(ats, "phenom")

        class H:
            def get(self, url, **kw): return R('<html><script>phApp.ddo = {"a":1};</script></html>')
        ats, p = A.detect(H(), "https://careers.zed.example.com/us/en", "auto")
        self.assertEqual(ats, "phenom")

    def test_phenom_asks_when_page_embeds_nothing(self):
        import adapters as A
        page = '<html><script>phApp.ddo = {"siteConfig": {}};</script></html>'
        calls = []

        class H:
            def get(self, url, **kw): return R(page)
            def post(self, url, **kw):
                calls.append(kw["json"]["from"])
                n = kw["json"]["from"]
                return R({"refineSearch": {"totalHits": 2, "data": {"jobs": TestPhenom._jobs(None, n, 2) if n < 2 else []}}})
        out, auth = A.phenom_list(H(), A._phenom_params("https://c.example.com/us/en"), {})
        self.assertEqual(len(out), 2)
        self.assertEqual(calls[0], 0)

    def test_phenom_unreadable_list_is_an_error(self):
        import adapters as A
        page = '<html>phApp.ddo = ' + json.dumps({"eagerLoadRefineSearch": {"totalHits": 3, "data": {"jobs": [{"foo": 1}]}}}) + ';</html>'

        class H:
            def get(self, url, **kw): return R(page)
            def post(self, url, **kw): return R({"refineSearch": {"data": {"jobs": []}}})
        with self.assertRaises(A.HttpError):
            A.phenom_list(H(), A._phenom_params("https://c.example.com/us/en"), {})


class TestQuietSites(unittest.TestCase):
    def setUp(self):
        from datetime import date
        self.today = date(2027, 6, 1)
        self.sites = [{"url": u, "company": u} for u in ("old_quiet", "old_active", "new_site", "broken", "zero", "due")]
        self.rows = {
            "old_quiet": dict(added="2027-01-01", last_status="OK", last_count=50, last_polled="2027-05-30"),
            "old_active": dict(added="2027-01-01", last_status="OK", last_count=50, last_polled="2027-05-30"),
            "new_site": dict(added="2027-05-01", last_status="OK", last_count=50, last_polled="2027-05-30"),
            "broken": dict(added="2027-01-01", last_status="FAILED", last_count=0, last_polled="2027-05-30"),
            "zero": dict(added="2027-01-01", last_status="OK", last_count=0, last_polled="2027-05-30"),
            "due": dict(added="2027-01-01", last_status="OK", last_count=50, last_polled="2027-05-20"),
        }
        self.last_new = {"old_quiet": "2027-01-10", "old_active": "2027-05-10", "due": "2027-01-10"}

    def test_only_old_quiet_healthy_recently_polled_sites_are_skipped(self):
        import jobhunt
        skip = jobhunt.quiet_sites(self.sites, self.rows, self.last_new, today=self.today)
        self.assertEqual([s["url"] for s in skip], ["old_quiet"])      # 'due' was last polled 12 days ago -> polled today

    def test_a_yield_brings_a_site_back_to_daily(self):
        import jobhunt
        self.last_new["old_quiet"] = "2027-05-31"
        self.assertEqual(jobhunt.quiet_sites(self.sites, self.rows, self.last_new, today=self.today), [])

    def test_store_adds_added_column_to_old_database(self):
        import sqlite3, tempfile
        from store import Store
        p = Path(tempfile.mkdtemp()) / "old.db"
        db = sqlite3.connect(str(p))
        db.executescript("CREATE TABLE sites(url TEXT PRIMARY KEY, company TEXT, ats TEXT, params TEXT, last_polled TEXT, last_ok TEXT, last_status TEXT, last_count INTEGER, fail_count INTEGER DEFAULT 0, last_error TEXT); INSERT INTO sites(url, company) VALUES('u','c');")
        db.commit(); db.close()
        st = Store(p)
        self.assertTrue(st.site_rows()["u"]["added"])
        st.sync_sites([{"url": "v", "company": "d"}])
        self.assertTrue(st.site_rows()["v"]["added"])
        self.assertEqual(st.last_new_job(), {})


class TestRadancy(unittest.TestCase):
    PAGE = ('<section id="search-results-list"><ul>'
            '<li><a href="/en/job/austin/it-manager/1/222" data-job-id="222"><h2>IT Manager</h2><span class="job-location">Austin, TX</span></a></li>'
            '<li><a href="/en/job/paris/service-manager/1/333" data-job-id="333"><h2>Service Manager</h2><span class="job-location">Paris, France</span></a></li>'
            '</ul></section><a href="/en/about">About</a>')

    def test_radancy_pages_until_no_new_jobs(self):
        import adapters as A
        urls = []

        class H:
            def get(self, url, **kw):
                urls.append(url)
                return R(TestRadancy.PAGE if url.endswith("/search-jobs") else
                         '<a href="/en/job/x/y/1/444" data-job-id="444"><h2>Project Manager</h2><span class="job-location">Rome, Italy</span></a>'
                         if url.endswith("?p=2") else "<html></html>")
        p = A._radancy_params("https://jobs.acme.example.com/en")
        out, auth = A.radancy_list(H(), p, {})
        self.assertEqual([j["ext_id"] for j in out], ["222", "333", "444"])
        self.assertEqual(out[0]["location"], "Austin, TX")
        self.assertEqual(out[0]["url"], "https://jobs.acme.example.com/en/job/austin/it-manager/1/222")
        self.assertTrue(auth)
        self.assertEqual(urls[1], "https://jobs.acme.example.com/en/search-jobs?p=2")

    def test_radancy_unreadable_is_an_error(self):
        import adapters as A

        class H:
            def get(self, url, **kw): return R("<html><body>nothing</body></html>")
        with self.assertRaises(A.HttpError):
            A.radancy_list(H(), A._radancy_params("https://x.example.com/en"), {})
        self.assertEqual(A.detect(None, "https://x.example.com/en", "radancy")[0], "radancy")


class TestRetiredUrlsAndPost(unittest.TestCase):
    def test_close_orphans_only_closes_urls_missing_from_the_sheet(self):
        import tempfile
        from store import Store
        st = Store(Path(tempfile.mkdtemp()) / "t.db")
        j = dict(title="IT Manager", location="", url="u", department="", posted="", salary="", description="", has_detail=False, remote=None)
        st.upsert_job("a1", "https://old.example.com/", "generic", "Acme", j)
        st.upsert_job("b1", "https://new.example.com/", "phenom", "Acme", j)
        self.assertEqual(st.close_orphans({"https://new.example.com/"}), 1)
        rows = {r["id"]: r["is_open"] for r in st.db.execute("SELECT id, is_open FROM jobs")}
        self.assertEqual(rows, {"a1": 0, "b1": 1})
        self.assertEqual(st.close_orphans({"https://new.example.com/"}), 0)

    def test_read_sites_can_include_disabled(self):
        import xlsxio
        d = make_workspace()
        self.assertGreaterEqual(len(xlsxio.read_sites(d / "sites.xlsx", include_disabled=True)), len(xlsxio.read_sites(d / "sites.xlsx")))

    def test_post_url_is_not_given_a_scheme_prefix(self):
        import xlsxio, openpyxl
        d = Path(tempfile.mkdtemp()) / "s.xlsx"
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Sites"
        ws.append(["Enabled", "Company", "URL", "Type"])
        ws.append(["Y", "RR", "POST https://x.com/api/jobs?page={page} | {}", "jsonapi"])
        ws.append(["Y", "Plain", "example.com/careers", "Auto"])
        wb.save(d)
        urls = [s["url"] for s in xlsxio.read_sites(d)]
        self.assertEqual(urls, ["POST https://x.com/api/jobs?page={page} | {}", "https://example.com/careers"])

    def test_jsonapi_post_with_body(self):
        import adapters as A
        seen = []

        class H:
            def post(self, url, **kw):
                seen.append((url, kw["json"]))
                return R({"jobs": [{"id": "1", "jobTitle": "IT Manager", "applyUrl": "https://x.com/j/1"}]} if "page=1&" in url else {"jobs": []})
        out, _ = A.jsonapi_list(H(), {"url": 'POST https://x.com/api/jobs?page={page}&perPage=50 | {"q": ""}'}, {})
        self.assertEqual([j["title"] for j in out], ["IT Manager"])
        self.assertEqual(seen[0], ("https://x.com/api/jobs?page=1&perPage=50", {"q": ""}))

    def test_radancy_without_language_prefix(self):
        import adapters as A
        self.assertEqual(A._radancy_params("https://careers.acme.example.com/")["lang"], "")
        urls = []

        class H:
            def get(self, url, **kw):
                urls.append(url)
                return R(TestRadancy.PAGE if url.endswith("/search-jobs") else "<html></html>")
        A.radancy_list(H(), A._radancy_params("https://careers.acme.example.com/"), {})
        self.assertEqual(urls[0], "https://careers.acme.example.com/search-jobs")


class TestGroupsAndDays(unittest.TestCase):
    def test_groups_and_days(self):
        import xlsxio, jobhunt
        self.assertEqual(xlsxio.parse_days("")[0], set(range(7)))
        self.assertEqual(xlsxio.parse_days("Daily")[0], set(range(7)))
        self.assertEqual(xlsxio.parse_days("Mon, Thu")[0], {0, 3})
        self.assertEqual(xlsxio.parse_days("Tuesday/Friday")[0], {1, 4})
        self.assertEqual(xlsxio.parse_days("Weekdays")[0], {0, 1, 2, 3, 4})
        self.assertEqual(xlsxio.parse_days("funday"), (set(range(7)), ["funday"]))
        sites = [{"company": "A", "url": "u1", "group": "Finance", "day": "Mon"},
                 {"company": "B", "url": "u2", "group": "Manufacturing", "day": "Tue, Fri"},
                 {"company": "C", "url": "u3", "group": "finance", "day": ""},
                 {"company": "D", "url": "u4", "group": "", "day": "Daily"}]
        got, note = jobhunt.pick_sites(sites, today=True, weekday=0)
        self.assertEqual([s["company"] for s in got], ["A", "C", "D"])
        got, _ = jobhunt.pick_sites(sites, group="Finance")
        self.assertEqual([s["company"] for s in got], ["A", "C"])
        got, _ = jobhunt.pick_sites(sites, group="finance", day="Tue")
        self.assertEqual([s["company"] for s in got], ["C"])
        got, _ = jobhunt.pick_sites(sites, today=True, weekday=4)
        self.assertEqual([s["company"] for s in got], ["B", "C", "D"])
        got, note = jobhunt.pick_sites(sites)          # no flags: everything, as before
        self.assertEqual(len(got), 4)


if __name__ == '__main__':
    unittest.main()
