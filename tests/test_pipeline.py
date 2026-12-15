import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
FIXTURE = ROOT / "tests" / "fixtures" / "profile.yaml"
import adapters  # noqa: E402
import jobhunt  # noqa: E402
import xlsxio  # noqa: E402
import scoring           # noqa: E402  # noqa: E402
from openpyxl import Workbook, load_workbook         # noqa: E402

GH_JOBS = {"jobs": [
    {"id": 1, "title": "Director of IT Service Delivery", "location": {"name": "Remote - Worldwide"}, "absolute_url": "https://boards.greenhouse.io/acme/jobs/1",
     "updated_at": "2026-12-01T00:00:00Z", "departments": [{"name": "IT"}],
     "content": "&lt;p&gt;Lead ServiceNow, ITIL, vendor management, VMware and Azure infrastructure. Budget and governance ownership. CISM a plus.&lt;/p&gt;"},
    {"id": 2, "title": "Software Engineer", "location": {"name": "Austin"}, "absolute_url": "x", "content": "python"},
    {"id": 3, "title": "Sales Intern", "location": {"name": "Remote"}, "absolute_url": "y", "content": "sell"},
    {"id": 4, "title": "Technology Risk Manager", "location": {"name": "Remote - United States"}, "absolute_url": "https://boards.greenhouse.io/acme/jobs/4",
     "content": "Third-party risk, governance, technology risk, audit."},
]}
LEVER = [
    {"id": "l1", "text": "IT Infrastructure Manager", "categories": {"location": "Lisbon, Portugal", "team": "IT"}, "hostedUrl": "https://jobs.lever.co/beta/l1",
     "descriptionPlain": "Manage VMware, Azure, AWS infrastructure, ITIL service delivery, vendor management.", "createdAt": 1764547200000},
    {"id": "l2", "text": "Warehouse Associate", "categories": {"location": "Ohio"}, "hostedUrl": "z", "descriptionPlain": "lift"},
]
WD_LIST = {"total": 2, "jobPostings": [
    {"title": "Head of IT Operations", "externalPath": "/job/Remote/Head-of-IT-Operations_R1", "locationsText": "Remote", "postedOn": "Posted Today"},
    {"title": "Truck Driver", "externalPath": "/job/Dallas/Driver_R2", "locationsText": "Dallas"},
]}
WD_DETAIL = {"jobPostingInfo": {"jobDescription": "<p>Own IT operations, ServiceNow, ITIL, infrastructure, risk and governance.</p>", "location": "Remote", "remoteType": "Remote"}}
CAREERS_HTML = '<html><body><a href="/careers/jobs/senior-it-risk-manager">Senior IT Risk Manager</a><a href="/careers/">Careers</a><a href="/careers/benefits">Benefits</a></body></html>'
JOB_HTML = '''<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Senior IT Risk Manager",
"description":"<p>Technology risk, governance, third-party risk, ServiceNow, audit.</p>","datePosted":"2026-12-05","jobLocationType":"TELECOMMUTE",
"hiringOrganization":{"name":"Delta"},"applicantLocationRequirements":{"@type":"Country","name":"Worldwide"},"identifier":{"value":"D-77"}}</script></head><body></body></html>'''


class R:
    def __init__(self, d): self.d = d
    @property
    def content(self): return self.text.encode()
    def json(self): return self.d
    @property
    def text(self): return self.d if isinstance(self.d, str) else json.dumps(self.d)


class FakeHttp:
    gh = GH_JOBS
    calls = []
    def __init__(self, *a, **k): pass
    def _route(self, method, url, kw):
        FakeHttp.calls.append((method, url))
        if "boards-api.greenhouse.io/v1/boards/acme/jobs" in url: return FakeHttp.gh
        if "api.lever.co/v0/postings/beta" in url: return LEVER
        if "myworkdayjobs.com/wday/cxs/gamma/Ext/jobs" in url: return WD_LIST
        if "wday/cxs/gamma/Ext/job/Remote" in url: return WD_DETAIL
        if url == "https://delta.example.com/careers": return CAREERS_HTML
        if "senior-it-risk-manager" in url: return JOB_HTML
        if "blocked.example.com" in url: raise adapters.HttpError("HTTP 403 for " + url, 403)
        if "jsapp.example.com" in url and url.endswith("/careers"):
            return '<html><body><div id="root"></div><script src="/app.js"></script></body></html>'
        if "icimsco.example.com" in url and url.endswith("/careers"):
            return '<html><body><a href="https://careers-icimsco.icims.com/jobs/search">Jobs</a>' + "x " * 900 + '</body></html>'
        if "sitemap.example.com" in url:
            if url.endswith("/careers"): return "<html><body>" + "hello " * 400 + "</body></html>"
            if url.endswith("/sitemap.xml"): return '<urlset><url><loc>https://sitemap.example.com/jobs/senior-it-infrastructure-manager-4411</loc></url><url><loc>https://sitemap.example.com/jobs/barista-9</loc></url><url><loc>https://sitemap.example.com/about</loc></url></urlset>'
            if "senior-it-infrastructure-manager" in url: return JOB_HTML
        if "embed.example.com/careers" in url:
            return '<iframe src="https://boards.greenhouse.io/embed/job_board?for=acme"></iframe>'
        raise adapters.HttpError(f"HTTP 404 for {url}", 404)
    def get(self, url, **kw): return R(self._route("GET", url, kw))
    def post(self, url, **kw): return R(self._route("POST", url, kw))


def make_workspace():
    d = Path(tempfile.mkdtemp())
    shutil.copy(FIXTURE, d / "profile.yaml")
    wb = Workbook(); ws = wb.active; ws.title = "Sites"
    ws.append(["Enabled", "Company", "URL", "Type", "Notes"])
    ws.append(["Y", "Acme", "https://boards.greenhouse.io/acme", "Auto", ""])
    ws.append(["Y", "Beta", "https://jobs.lever.co/beta", "Auto", ""])
    ws.append(["Y", "Gamma", "https://gamma.wd5.myworkdayjobs.com/en-US/Ext", "Auto", ""])
    ws.append(["Y", "Delta", "https://delta.example.com/careers", "Auto", ""])
    ws.append(["Y", "Broken", "https://jobs.ashbyhq.com/nope", "Auto", ""])
    ws.append(["N", "Disabled", "https://jobs.lever.co/off", "Auto", ""])
    ws2 = wb.create_sheet("More"); ws2.append(["Company", "URL"]); ws2.append(["Extra", "extra.example.com/jobs"])
    wb.save(d / "sites.xlsx")
    return d


def args(d, **kw):
    base = dict(profile=str(d / "profile.yaml"), batch=None, all=True, only=None, redetect=False, rescore=False, no_llm=True, no_embed=True)
    base.update(kw)
    return SimpleNamespace(**base)


class TestPipeline(unittest.TestCase):
    def setUp(self):
        adapters_http = adapters.Http
        self._orig = adapters_http
        adapters.Http = FakeHttp
        FakeHttp.calls = []
        FakeHttp.gh = json.loads(json.dumps(GH_JOBS))
        self.d = make_workspace()

    def tearDown(self):
        adapters.Http = self._orig

    def jobs(self):
        wb = load_workbook(self.d / "jobs.xlsx")
        ws = wb["Jobs"]
        head = [c.value for c in ws[1]]
        return [dict(zip(head, [c.value for c in row])) for row in ws.iter_rows(min_row=2) if row[0].value is not None], wb

    def test_sites_reader(self):
        s = xlsxio.read_sites(self.d / "sites.xlsx")
        self.assertEqual([x["company"] for x in s], ["Acme", "Beta", "Gamma", "Delta", "Broken", "Extra"])   # disabled skipped, 2nd tab read
        self.assertTrue(s[-1]["url"].startswith("https://"))

    def test_detect(self):
        self.assertEqual(adapters.detect(None, "https://job-boards.greenhouse.io/acme", "auto"), ("greenhouse", {"slug": "acme"}))
        self.assertEqual(adapters.detect(None, "https://jobs.eu.lever.co/x", "auto"), ("lever", {"slug": "x", "eu": True}))
        a, p = adapters.detect(None, "https://foo.wd3.myworkdayjobs.com/en-US/Careers/job/x", "auto")
        self.assertEqual((a, p["tenant"], p["wd"], p["site"]), ("workday", "foo", "wd3", "Careers"))
        self.assertEqual(adapters.detect(None, "https://x.com/y", "generic")[0], "generic")
        self.assertEqual(adapters.match_ats('<iframe src="https://boards.greenhouse.io/embed/job_board?for=zeta">', "greenhouse"), {"slug": "zeta"})
        self.assertIsNone(adapters.match_ats('<script src="https://boards.greenhouse.io/assets/x.js">', "greenhouse"))

    def test_full_run_and_persistence(self):
        self.assertEqual(jobhunt.cmd_run(args(self.d)), 0)
        rows, wb = self.jobs()
        titles = {r["Title"]: r for r in rows}
        # relevant jobs found from all four adapters
        for t in ["Director of IT Service Delivery", "IT Infrastructure Manager", "Head of IT Operations", "Senior IT Risk Manager", "Technology Risk Manager"]:
            self.assertIn(t, titles)
        # irrelevant jobs never stored
        for t in ["Software Engineer", "Sales Intern", "Warehouse Associate", "Truck Driver"]:
            self.assertNotIn(t, titles)
        self.assertGreater(titles["Director of IT Service Delivery"]["Score"], 70)
        self.assertEqual(rows[0]["Title"], "Director of IT Service Delivery")  # sorted best-first
        self.assertIn("Region-restricted", titles["Technology Risk Manager"]["Flags"])  # remote, US only
        self.assertTrue(titles["Director of IT Service Delivery"]["Link"].startswith("https://"))
        # sites health sheet shows the broken site
        sites = {r[0].value: [c.value for c in r] for r in wb["Sites"].iter_rows(min_row=2)}
        self.assertEqual(sites["Broken"][5], "FAILED")
        self.assertEqual(sites["Acme"][3], "greenhouse")
        self.assertEqual(sites["Delta"][3], "generic")
        self.assertEqual(len(list(wb["Run Log"].iter_rows(min_row=2))), 1)

        # --- user edits the tracker
        ws = wb["Jobs"]
        head = [c.value for c in ws[1]]
        for row in ws.iter_rows(min_row=2):
            if row[head.index("Title")].value == "Director of IT Service Delivery":
                row[head.index("Status")].value = "Applied"
                row[head.index("Notes")].value = "Spoke to recruiter Dec 14"
                row[head.index("Applied Date")].value = "2026-12-14"
        wb.save(self.d / "jobs.xlsx")

        # --- day 2: Acme removed job 1 and added a new relevant job; unchanged jobs must not be re-fetched
        FakeHttp.gh["jobs"] = [j for j in FakeHttp.gh["jobs"] if j["id"] != 1] + [
            {"id": 9, "title": "IT Governance Risk Compliance Manager", "location": {"name": "Remote - Worldwide"}, "absolute_url": "https://boards.greenhouse.io/acme/jobs/9",
             "content": "GRC, governance, audit, SOX, ITIL"}]
        FakeHttp.calls = []
        jobhunt.cmd_run(args(self.d))
        rows, wb = self.jobs()
        titles = {r["Title"]: r for r in rows}
        d = titles["Director of IT Service Delivery"]
        self.assertEqual((d["Status"], d["Notes"]), ("Applied", "Spoke to recruiter Dec 14"))   # edits survived
        self.assertIn("CLOSED", d["Flags"])                                                    # disappeared -> flagged, not deleted
        self.assertIn("IT Governance Risk Compliance Manager", titles)                         # new job picked up
        detail_calls = [c for c in FakeHttp.calls if "wday/cxs/gamma/Ext/job/" in c[1] or "senior-it-risk-manager" in c[1]]
        self.assertEqual(detail_calls, [])                                                     # known jobs: no repeat detail fetches
        self.assertEqual(len(list(wb["Run Log"].iter_rows(min_row=2))), 2)
        self.assertTrue(list((self.d / "backups").glob("jobs_*.xlsx")))                        # backup made

    def test_batching_rotates(self):
        jobhunt.cmd_run(args(self.d, all=False, batch=2))
        jobhunt.cmd_run(args(self.d, all=False, batch=2))
        jobhunt.cmd_run(args(self.d, all=False, batch=2))
        from store import Store
        st = Store(self.d / "jobhunt.db")
        polled = [r for r in st.site_rows().values() if r["last_polled"]]
        self.assertEqual(len(polled), 6)      # 3 runs x 2 sites covered all six, none twice before all done

    def test_locked_file_fallback(self):
        jobhunt.cmd_run(args(self.d))
        import os
        real = os.replace
        calls = {"n": 0}
        def flaky(a, b):
            calls["n"] += 1
            if str(b).endswith("jobs.xlsx"):
                raise PermissionError("locked by Excel")
            return real(a, b)
        xlsxio.os.replace = flaky
        try:
            jobhunt.cmd_run(args(self.d))
        finally:
            xlsxio.os.replace = real
        self.assertTrue((self.d / "jobs_latest.xlsx").exists())

    def test_rescore_no_network(self):
        jobhunt.cmd_run(args(self.d))
        FakeHttp.calls = []
        self.assertEqual(jobhunt.cmd_rescore(SimpleNamespace(profile=str(self.d / "profile.yaml"), no_embed=True)), 0)
        self.assertEqual(FakeHttp.calls, [])


    def test_adecco_replays_captured_request(self):
        import adapters

        class R:
            def __init__(s, d): s.d = d
            def json(s): return s.d
        calls = []

        class H:
            def post(s, url, json=None, **kw):
                calls.append((url, json))
                if len(calls) == 1:
                    return R({"jobs": [{"jobId": "CA-1", "jobTitle": "IT Manager", "jobLocation": "Toronto, Ontario", "applyUri": "https://a/1"}]})
                return R({"jobs": []})
        out, _ = adapters.adecco_list(H(), {"url": "https://www.adecco.com/en-ca/job-search"}, {})
        url, body = calls[0]
        self.assertTrue(body["filtersToDisplay"].startswith("{FD2B251A"))      # country id list from the captured request
        self.assertEqual(body["countryCode"], "CA")
        self.assertNotIn("PublishedRegionCodeId", body["queryString"])
        self.assertIn("rows=50&start=0", body["queryString"])
        self.assertEqual(out[0]["location"], "Toronto, Ontario, Canada")
        calls.clear()
        adapters.adecco_list(H(), {"url": "https://www.adecco.com/en-gr/candidates/job"}, {})
        self.assertIn("swpjobs/companyjobsearch", calls[0][0])
        self.assertEqual(calls[0][1]["queryString"].count("rows="), 1)

    def test_regions_and_country_names(self):
        from geo import place_info, countries, region_of, canonical_country, REGIONS
        self.assertEqual(len(REGIONS), 10)
        self.assertEqual(place_info("Belfast, Northern Ireland, United Kingdom")["country"], "United Kingdom")
        self.assertEqual(place_info("Dublin, Ireland")["region"], "European Union")
        self.assertEqual(place_info("Albuquerque, New Mexico")["country"], "United States")
        self.assertEqual(place_info("Mexico City, Mexico")["region"], "Latin America")
        self.assertEqual(place_info("Istanbul, Turkey")["country"], "T\u00fcrkiye")
        self.assertEqual(place_info("Ankara, T\u00fcrkiye")["region"], "Europe (non-EU)")
        self.assertEqual(place_info("Hong Kong")["country"], "Hong Kong SAR")
        self.assertEqual(place_info("Macau")["country"], "Macao SAR")
        self.assertNotIn("China", countries("Hong Kong"))
        self.assertEqual(place_info("Atlanta, Georgia")["country"], "United States")
        self.assertEqual(place_info("Tbilisi, Georgia")["country"], "Georgia")
        self.assertEqual(place_info("Lebanon, New Hampshire")["country"], "United States")
        self.assertEqual(place_info("Beirut, Lebanon")["region"], "Middle East")
        self.assertEqual(place_info("Port Moresby, Papua New Guinea")["country"], "Papua New Guinea")
        self.assertEqual(place_info("Juba, South Sudan")["country"], "South Sudan")
        self.assertEqual(place_info("Remote - EMEA")["region"], "Europe, Middle East & Africa")
        self.assertEqual(region_of("Thailand"), "Southeast Asia")
        self.assertEqual(region_of("India"), "South & Central Asia")
        self.assertEqual(region_of("Australia"), "Oceania")
        for old, new in (("Turkey", "T\u00fcrkiye"), ("turkiye", "T\u00fcrkiye"), ("Hong Kong", "Hong Kong SAR"), ("UK", "United Kingdom")):
            self.assertEqual(canonical_country(old), new)


class TestDiagnose(unittest.TestCase):
    def run_one(self, url, browser=False):
        import diagnose
        FakeHttp.gh = json.loads(json.dumps(GH_JOBS))
        prof = jobhunt.load_profile(FIXTURE)
        sc = scoring.Scorer(prof)
        ctx = {"workday_search_terms": [""], "max_jobs_per_site": 20, "generic_max_links": 5, "plausible": sc.plausible}
        return diagnose.diagnose(FakeHttp(), {"url": url, "company": "x", "type": "Auto"}, ctx, browser)

    def test_cases(self):
        d = self.run_one("https://blocked.example.com/careers"); self.assertEqual(d["result"], "BLOCKED"); self.assertEqual(d["suggest_type"], "playwright")
        d = self.run_one("https://nothere.example.com/careers"); self.assertEqual(d["result"], "NOT FOUND")
        d = self.run_one("https://jsapp.example.com/careers"); self.assertEqual(d["result"], "EMPTY"); self.assertIn("JavaScript", d["what"]); self.assertEqual(d["suggest_type"], "playwright")
        d = self.run_one("https://icimsco.example.com/careers"); self.assertIn("iCIMS", d["unsupported"])
        d = self.run_one("https://sitemap.example.com/careers"); self.assertEqual(d["result"], "PARTIAL"); self.assertEqual(d["listed"], 1)   # barista filtered by title gate
        d = self.run_one("https://embed.example.com/careers"); self.assertEqual((d["result"], d["ats"]), ("OK", "greenhouse"))
        d = self.run_one("https://boards.greenhouse.io/acme"); self.assertEqual((d["result"], d["listed"]), ("OK", 4))
        d = self.run_one("https://jobs.lever.co/ghost"); self.assertEqual(d["result"], "NOT FOUND"); self.assertIn("lever", d["what"])

    def test_check_command_writes_report(self):
        d = make_workspace()
        wb = load_workbook(d / "sites.xlsx"); ws = wb["Sites"]
        ws.append(["Y", "Blocked", "https://blocked.example.com/careers", "Auto", ""]); wb.save(d / "sites.xlsx")
        adapters.Http, orig = FakeHttp, adapters.Http
        try:
            jobhunt.cmd_check(SimpleNamespace(profile=str(d / "profile.yaml"), only=None, browser=False))
        finally:
            adapters.Http = orig
        rep = load_workbook(d / "site_check.xlsx")
        rows = [[c.value for c in r] for r in rep["Site Check"].iter_rows(min_row=2)]
        self.assertEqual(rows[0][0], "BLOCKED")                  # worst first
        self.assertEqual(sum(1 for r in rows if r[0] == "OK"), 3)       # Acme, Beta, Gamma (real boards)
        self.assertEqual(sum(1 for r in rows if r[0] == "PARTIAL"), 1)  # Delta (generic page = sample only)
        self.assertEqual(dict((r[0].value, r[1].value) for r in rep["Summary"].iter_rows(min_row=2))["TOTAL"], len(rows))


class TestScoring(unittest.TestCase):
    def setUp(self):
        self.s = scoring.Scorer(jobhunt.load_profile(FIXTURE))

    def test_title_gate(self):
        self.assertTrue(self.s.plausible("Director, IT Service Delivery"))
        self.assertTrue(self.s.plausible("Manager, Third-Party Risk"))
        self.assertFalse(self.s.plausible("Registered Nurse"))
        self.assertFalse(self.s.plausible("Junior IT Infrastructure Analyst"))
        for bad in ["Marketing Manager", "Credit Risk Manager", "Senior Infrastructure Engineer", "IT Support Specialist",
                    "Regional Sales Director", "Application Development Manager", "Procurement Manager, Facilities"]:
            self.assertFalse(self.s.plausible(bad), bad)
        for good in ["Technology Risk Manager - Cyber", "Head of IT Operations", "Director, Infrastructure", "Infrastructure Manager",
                     "Senior Manager, IT Service Delivery", "Vendor Management Lead", "IT Governance Manager"]:
            self.assertTrue(self.s.plausible(good), good)

    def test_onsite_elsewhere_scores_lower(self):
        base = dict(title="IT Infrastructure Manager", description="vmware azure itil", has_detail=True)
        remote = self.s.score(dict(base, location="Remote", remote=True))[0]
        onsite = self.s.score(dict(base, location="Kuala Lumpur, Malaysia"))[0]   # a country neither favored nor excluded
        self.assertGreater(remote, onsite + 8)


if __name__ == "__main__":
    unittest.main()
