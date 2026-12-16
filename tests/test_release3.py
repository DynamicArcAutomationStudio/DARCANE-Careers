"""Tests for release 3 (0.3.1): iCIMS reader, Phenom host detection, lower-priority title terms."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
FIXTURE = ROOT / "tests" / "fixtures" / "profile.yaml"
import adapters  # noqa: E402
import jobhunt  # noqa: E402
import scoring  # noqa: E402


class R:
    def __init__(self, d): self.d = d
    @property
    def content(self): return self.text.encode()
    def json(self): return self.d
    @property
    def text(self): return self.d if isinstance(self.d, str) else json.dumps(self.d)


class TestIcims(unittest.TestCase):
    ROW = ('<div class="row"><div class="col-xs-6 header left"><span class="sr-only field-label">Job Locations</span><span>\nUS-TX-Austin</span></div>'
           '<div class="col-xs-12 title"><a href="https://careers-acme.icims.com/jobs/{i}/{slug}/job?in_iframe=1" class="iCIMS_Anchor" title="{i} - {t}">'
           '<span class="sr-only field-label">Job Posting Title</span><h3>\n{t}</h3></a></div>'
           '<div class="col-xs-12 additionalFields"><dl><div><dt>Requisition ID</dt><dd><span>2026-{i}</span></dd></div></dl></div></div>')

    def _page(self, *jobs):
        return '<html><body><div class="iCIMS_JobsTable">' + "".join(self.ROW.format(i=i, slug=t.lower().replace(" ", "-"), t=t) for i, t in jobs) + "</div></body></html>"

    def test_icims_pages_fields_and_detect(self):
        import adapters as A
        pages = {0: self._page((101, "IT Operations Manager"), (102, "Service Delivery Manager")), 1: self._page((103, "Project Manager"))}
        urls = []

        class H:
            def get(self, url, **kw):
                urls.append(url)
                n = int(url.rsplit("pr=", 1)[1])
                return R(pages.get(n, "<html><body></body></html>"))
        out, auth = A.icims_list(H(), A._icims_params("https://careers-acme.icims.com/jobs/search"), {})
        self.assertEqual([j["ext_id"] for j in out], ["101", "102", "103"])
        self.assertEqual(out[0]["title"], "IT Operations Manager")
        self.assertEqual(out[0]["url"], "https://careers-acme.icims.com/jobs/101/it-operations-manager/job")
        self.assertEqual(out[0]["location"], "US-TX-Austin")
        self.assertTrue(auth)
        self.assertTrue(urls[0].endswith("/jobs/search?ss=1&searchLocation=&in_iframe=1&pr=0"))
        self.assertEqual(A.detect(None, "https://careers-acme.icims.com/jobs/search", "auto")[0], "icims")
        self.assertEqual(A.detect(None, "https://jobs.acme.example.com/", "icims")[0], "icims")

    def test_icims_falls_back_to_the_browser_when_refused(self):
        import adapters as A
        pages = {0: self._page((201, "IT Manager")), 1: self._page((202, "Program Manager"))}
        shown = []

        class H:
            def get(self, url, **kw): raise A.HttpError("HTTP 405 for " + url)
        orig = A.render_icims
        A.render_icims = lambda url: (shown.append(url), pages.get(int(url.rsplit("pr=", 1)[1]), "<html></html>"))[1]
        try:
            out, auth = A.icims_list(H(), {"base": "https://x.icims.com"}, {})
        finally:
            A.render_icims = orig
        self.assertEqual([j["ext_id"] for j in out], ["201", "202"])
        self.assertTrue(auth)
        self.assertEqual(len(shown), 3)
        self.assertTrue(all("in_iframe" not in u for u in shown))

    def test_icims_unreadable_is_an_error_but_empty_board_is_not(self):
        import adapters as A

        class H:
            def __init__(self, body): self.body = body
            def get(self, url, **kw): return R(self.body)
        with self.assertRaises(A.HttpError):
            A.icims_list(H("<html><body>login</body></html>"), {"base": "https://x.icims.com"}, {})
        out, auth = A.icims_list(H("<html>iCIMS ... No jobs found</html>"), {"base": "https://x.icims.com"}, {})
        self.assertEqual((out, auth), ([], True))

class TestLowerPriorityAndPhenomHost(unittest.TestCase):
    def test_lower_priority_terms_cost_points_but_keep_the_job(self):
        prof = jobhunt.load_profile(FIXTURE)
        job = dict(title="Director, IT Service Delivery", description="vmware azure itil infrastructure", has_detail=True, location="Remote", remote=True)
        base = scoring.Scorer(prof).score(job)
        prof2 = dict(prof, lower_priority_title_terms=["service delivery"], lower_priority_points=15)
        low = scoring.Scorer(prof2).score(job)
        self.assertGreater(base[0], 0)
        self.assertTrue(0 < base[0] - low[0] <= 15.01)   # the score is capped at 100, so the drop can be a little under 15
        self.assertIn("Lower priority", low[2])
        self.assertNotIn("Lower priority", base[2])
        # a title the terms do not match is untouched
        other = dict(job, title="Head of IT Operations")
        self.assertEqual(scoring.Scorer(prof).score(other)[0], scoring.Scorer(prof2).score(other)[0])

    def test_phenom_detected_from_cdn_script_only_by_host(self):
        class H:
            def __init__(self, body): self.body = body
            def get(self, url, **kw): return R(self.body)
        A = adapters
        self.assertEqual(A.detect(H('<script src="//cdn.phenompeople.com/CareerConnectResources/x.js"></script>'), "https://c.example.com/us/en", "auto")[0], "phenom")
        self.assertNotEqual(A.detect(H('<p>see cdn.phenompeople.com.evil.example for more</p>'), "https://c.example.com/us/en", "auto")[0], "phenom")


if __name__ == "__main__":
    unittest.main()
