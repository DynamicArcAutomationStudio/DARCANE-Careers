"""Explain WHY a site returns no jobs, and what to do about it. Used by `check` (all sites) and `diagnose <url>`."""
import re

from bs4 import BeautifulSoup

import adapters
from adapters import HttpError

# ATS products we don't have an adapter for yet - reported so you know what a site runs on.
UNSUPPORTED = {
    "iCIMS": r"icims\.com", "Taleo (Oracle)": r"taleo\.net", "SuccessFactors (SAP)": r"successfactors\.(?:com|eu)|jobs\.sap\.com",
"Jobvite": r"jobvite\.com", "Teamtailor": r"teamtailor\.com",
    "Personio": r"\.jobs\.personio\.(?:de|com)", "BambooHR": r"\.bamboohr\.com", "Breezy": r"breezy\.hr", "JazzHR": r"applytojob\.com",
    "Phenom": r"phenompeople\.com|phenom\.com", "Avature": r"avature\.net", "UKG/UltiPro": r"ultipro\.com|ukg\.com",
    "ADP": r"workforcenow\.adp\.com|recruiting\.adp\.com", "Workday (myworkdaysite)": r"myworkdaysite\.com", "Rippling": r"ats\.rippling\.com",
    "Dayforce": r"dayforcehcm\.com", "Pinpoint": r"pinpointhq\.com", "Cornerstone": r"csod\.com", "Beamery": r"beamery\.com",
    "Greenhouse (custom domain)": r"grnh\.se", "SmartRecruiters (custom)": r"smartrecruiters\.com/oneclick",
}
JS_MARKERS = re.compile(r'__NEXT_DATA__|id="root"|id="app"|ng-app|data-reactroot|__NUXT__|<app-root|id="__next"', re.I)


def classify_error(e):
    st = getattr(e, "status", None)
    msg = str(e)
    if st == 429:
        return "RATE LIMITED", "HTTP 429: the site asked us to slow down (it often works on a retry; Workday does this).", "", \
               "Re-run just this site later:  darcane check --only \"<company>\".  A normal run retries it every day automatically."
    if st in (401, 403):
        return "BLOCKED", f"HTTP {st}: the site's bot protection refuses automated requests.", "playwright", \
               "Try Type=playwright (real browser). If that also fails, open a job on the site and look for a Workday/Greenhouse/etc. URL to use instead, or skip it."
    if st in (404, 410):
        return "NOT FOUND", f"HTTP {st}: that URL does not exist (moved company page, wrong slug, or the company switched job platforms).", "", \
               "Open the careers page in your browser, click through to the full job list, and paste that URL."
    if st:
        return "ERROR", f"HTTP {st} from the server.", "", "Retry later; if it persists the site may be down."
    low = msg.lower()
    if any(k in low for k in ("timed out", "timeout")):
        return "UNREACHABLE", "Timed out.", "", "Retry; if it repeats, the site is slow or blocking automated traffic (try Type=playwright)."
    if any(k in low for k in ("name or service", "getaddrinfo", "nodename", "failed to resolve", "name resolution")):
        return "UNREACHABLE", "Domain name does not resolve (typo or dead domain).", "", "Check the URL spelling."
    if "ssl" in low or "certificate" in low:
        return "UNREACHABLE", "SSL/certificate problem.", "", "Try the URL in a browser; may need http:// or a corrected host name."
    return "UNREACHABLE", msg[:160], "", "Check the URL in a browser, then retry."


def _page_facts(html):
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    text_len = len(soup.get_text(" ", strip=True))
    return text_len


def _unsupported(html, url):
    hay = url + " " + html
    return [name for name, pat in UNSUPPORTED.items() if re.search(pat, hay, re.I)]


def _try_browser(http, site, ctx, out):
    try:
        jobs, _ = adapters.playwright_list(http, {"url": site["url"]}, ctx)
    except HttpError as e:
        out["notes"].append(f"Browser test not run: {str(e)[:120]}")
        return False
    except Exception as e:
        out["notes"].append(f"Browser test failed: {type(e).__name__}: {str(e)[:120]}")
        return False
    if jobs:
        out["browser_ok"] = len(jobs)
        return True
    out["notes"].append("Browser test: still no jobs found.")
    return False


def diagnose(http, site, ctx, use_browser=False):
    """-> dict(result, ats, listed, what, fix, suggest_type, suggest_url, unsupported, notes)"""
    out = {"result": "", "ats": "", "listed": 0, "what": "", "fix": "", "suggest_type": "", "suggest_url": "",
           "unsupported": "", "notes": []}
    url = site["url"]
    try:
        ats, p = adapters.detect(http, url, site["type"])
    except ValueError as e:
        out.update(result="ERROR", what=str(e), fix="Set Type back to Auto, or correct the URL.")
        return out
    except HttpError as e:
        r, what, st, fix = classify_error(e)
        out.update(result=r, what=what, fix=fix, suggest_type=st)
        if r in ("BLOCKED", "UNREACHABLE", "RATE LIMITED") and use_browser and _try_browser(http, site, ctx, out):
            out.update(result="OK (browser)", what=f"Plain request failed but a real browser found {out['browser_ok']} jobs/links.",
                       fix="Set Type=playwright for this row.", suggest_type="playwright")
        return out
    out["ats"] = ats
    list_fn, detail_fn = adapters.ADAPTERS[ats]
    try:
        jobs, _ = list_fn(http, p, ctx)
    except HttpError as e:
        r, what, st, fix = classify_error(e)
        if ats not in ("generic", "playwright") and getattr(e, "status", None) in (404, 410):
            what = f"Detected {ats} board '{p.get('slug') or p.get('site')}' but its API says it does not exist."
            fix = "The company may have changed job platforms. Open the careers page, click a job, and paste the board URL you land on."
        out.update(result=r, what=what, fix=fix, suggest_type=st)
        if r == "BLOCKED" and use_browser and _try_browser(http, site, ctx, out):
            out.update(result="OK (browser)", what=f"Plain request blocked but browser found {out['browser_ok']} jobs/links.",
                       fix="Set Type=playwright for this row.", suggest_type="playwright")
        return out
    except Exception as e:
        out.update(result="ERROR", what=f"{type(e).__name__}: {str(e)[:160]}", fix="Open an issue on GitHub with this message and the URL.")
        return out

    out["listed"] = len(jobs)
    if ats not in ("generic", "playwright"):
        if jobs:
            out.update(result="OK", what=f"{ats} board with {len(jobs)} posting(s).")
            if p and ats == "workday":
                out["notes"].append("Workday: a full run searches each term in profile.yaml.")
        else:
            out.update(result="EMPTY", what=f"{ats} board is valid but lists 0 openings right now.", fix="Nothing to do unless you expect openings; it is re-checked every run.")
        if not re.search(PATTERN_HINT.get(ats, "$^"), url, re.I):
            out["suggest_url"] = f"(found embedded {ats} board on the page; using it automatically)"
        return out

    # ---- generic path: we can only see what is on the ONE page we load, so this is never full coverage
    structured = sum(1 for j in jobs if j.get("has_detail"))
    if jobs and structured:
        out.update(result="PARTIAL", what=f"{len(jobs)} job(s) with structured JobPosting data on this page. Only this page is read, so long or paginated lists are not fully covered.",
                   fix="Paste a SEARCH-RESULTS URL (search your keywords + remote in the site, copy the address) so the page itself is already filtered.")
        return out
    if jobs:
        sample = [j for j in jobs if j["weak_title"]][:2]
        good, lens = 0, []
        for j in sample:
            try:
                adapters.generic_detail(http, p, j, ctx)
                good += 0 if j.get("no_structured_data") else 1
                lens.append(len(j.get("description") or ""))
            except Exception:
                lens.append(0)
        if good:
            out.update(result="PARTIAL", what=f"{len(jobs)}+ job link(s) found; detail pages have structured data.",
                       fix="Paste a SEARCH-RESULTS URL (keywords + remote already applied) so the first page holds the jobs you want.")
        elif lens and max(lens) < 400:
            out.update(result="WEAK", what="Job-looking links found, but their detail pages are nearly empty (JavaScript-rendered), so titles/descriptions can't be read.",
                       fix="Set Type=playwright, or find a real Workday/Greenhouse/etc. board URL via a job's address.", suggest_type="playwright")
        else:
            out.update(result="PARTIAL", what=f"{len(jobs)}+ job link(s) found; detail pages give page text only (less precise scoring).",
                       fix="Paste a SEARCH-RESULTS URL (keywords + remote already applied) so the first page holds the jobs you want.")
        return out

    # nothing found - explain why
    html = ""
    try:
        html = http.get(url).text
    except Exception:
        pass
    uns = _unsupported(html, url)
    out["unsupported"] = ", ".join(uns)
    text_len = _page_facts(html) if html else 0
    js = bool(JS_MARKERS.search(html)) or text_len < 1500
    if uns:
        out.update(result="EMPTY", what=f"Page appears to use {', '.join(uns)}, which has no adapter yet and no readable job data.",
                   fix="Try Type=playwright. Report the platform(s) shown here in a GitHub issue; common ones can get a proper adapter.", suggest_type="playwright")
    elif js:
        out.update(result="EMPTY", what=f"Page is a JavaScript app (only {text_len} chars of text before scripts run); plain requests see an empty shell.",
                   fix="Set Type=playwright. Better: click a job and check whether its URL is on Workday/Greenhouse/Lever/etc., and paste that.", suggest_type="playwright")
    else:
        out.update(result="EMPTY", what="Page loads but has no job links, no JobPosting data, and no usable sitemap. It may be a landing page rather than the job list.",
                   fix="Click 'View all jobs' / 'Search jobs' on the site and paste THAT URL.")
    if use_browser and _try_browser(http, site, ctx, out):
        out.update(result="OK (browser)", what=f"Plain request found nothing, but a real browser found {out['browser_ok']} jobs/links.",
                   fix="Set Type=playwright for this row.", suggest_type="playwright")
    return out


PATTERN_HINT = {"greenhouse": r"greenhouse\.io", "lever": r"lever\.co", "ashby": r"ashbyhq\.com", "workday": r"myworkdayjobs\.com",
                "smartrecruiters": r"smartrecruiters\.com", "workable": r"workable\.com", "recruitee": r"recruitee\.com",
                "oracle_hcm": r"oraclecloud\.com", "eightfold": r"eightfold\.ai|domain=", "sf_rmk": r"."}
