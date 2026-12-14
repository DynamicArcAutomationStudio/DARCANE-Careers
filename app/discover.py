"""Finds out which job platform / data endpoint each careers page really uses.

Opens each page in a real (headless) browser like an ordinary visitor, records the network requests the page makes,
and looks for known applicant-tracking-system (ATS) signatures and for JSON responses that look like a list of jobs.
It never logs in, never clicks anything but scrolls, and stops on an access-denied page.
Output: discovery.json (attach it to a GitHub issue to request a new adapter) and discovery.xlsx (readable summary).
"""
import json
import re
import time

SIGNATURES = [
    ("workday", r"([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:wday/cxs/([\w-]+)/([\w-]+)|(?:[a-z]{2}(?:[-_][A-Za-z]{2})?/)?([\w%.-]+))"),
    ("oracle_hcm", r"([\w-]+\.fa\.[\w-]+\.oraclecloud\.com)[^\"'\s]*?(?:sites/([\w-]+)|siteNumber=([\w-]+))"),
    ("eightfold", r"([\w.-]+)/api/pcsx/search|/api/apply/v2/jobs"),
    ("greenhouse", r"boards-api\.greenhouse\.io/v1/boards/([\w-]+)|(?:job-boards|boards)\.greenhouse\.io/([\w-]+)"),
    ("lever", r"api\.(?:eu\.)?lever\.co/v0/postings/([\w.-]+)|jobs\.(?:eu\.)?lever\.co/([\w.-]+)"),
    ("ashby", r"api\.ashbyhq\.com/posting-api/job-board/([\w%.-]+)|jobs\.ashbyhq\.com/([\w%.-]+)"),
    ("smartrecruiters", r"api\.smartrecruiters\.com/v1/companies/([\w-]+)|(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)"),
    ("workable", r"apply\.workable\.com/(?:api/v\d/accounts/)?([\w-]+)"),
    ("recruitee", r"([\w-]+)\.recruitee\.com"),
    ("icims", r"([\w-]+)\.icims\.com"),
    ("taleo", r"([\w-]+)\.taleo\.net/careersection/([\w-]+)"),
    ("successfactors", r"(career\d*\.successfactors\.(?:com|eu)|[\w.-]+\.jobs2web\.com|\.sapsf\.(?:com|eu))|/search/\?q=.*startrow=|jobTitle-link"),
    ("jobvite", r"jobs\.jobvite\.com/([\w-]+)"),
    ("personio", r"([\w-]+)\.jobs\.personio\.(?:de|com)"),
    ("bamboohr", r"([\w-]+)\.bamboohr\.com/(?:careers|jobs)"),
    ("teamtailor", r"([\w-]+)\.teamtailor\.com"),
    ("phenom", r"phenompeople\.com|cdn\.phenompeople|/widgets\?|\"ddoKey\""),
    ("avature", r"([\w-]+)\.avature\.net"),
    ("adp", r"workforcenow\.adp\.com|recruiting\.adp\.com"),
    ("ukg", r"recruiting\d*\.ultipro\.com|ukg\.com/.*careers"),
    ("brassring", r"sjobs\.brassring\.com|krb-sjobs"),
    ("loxo", r"app\.loxo\.co/([\w-]+)"),
    ("jazzhr", r"([\w-]+)\.applytojob\.com"),
    ("breezy", r"([\w-]+)\.breezy\.hr"),
    ("hiringroom", r"([\w-]+)\.hiringroom\.com"),
    ("pandape", r"pandape\.computrabajo\.com"),
    ("computrabajo", r"computrabajo\.com"),
    ("beamery", r"beamery\.com"),
    ("radancy", r"radancy|tmpwebeng"),
]
_SIG = [(n, re.compile(p, re.I)) for n, p in SIGNATURES]
_TITLE_KEYS = {"title", "jobtitle", "job_title", "name", "positionname", "position_name", "text", "jobopeningname", "posting_title"}
_ID_KEYS = {"id", "jobid", "job_id", "requisitionid", "reqid", "externalid", "url", "applyurl", "absolute_url", "jobposturl", "link", "slug", "path"}
_BLOCK = re.compile(r"access denied|forbidden|request blocked|are you a robot|verify you are human|captcha|attention required", re.I)


def find_job_lists(node, path="$", out=None, depth=0):
    """Locate arrays of >=3 dicts that look like job postings inside a JSON value."""
    out = [] if out is None else out
    if depth > 6:
        return out
    if isinstance(node, list):
        dicts = [x for x in node if isinstance(x, dict)]
        if len(dicts) >= 3:
            keys = {k.lower() for d in dicts[:5] for k in d}
            if keys & _TITLE_KEYS and keys & _ID_KEYS:
                tk = next((k for k in dicts[0] if k.lower() in _TITLE_KEYS), None)
                titles = [str(d.get(tk, ""))[:70] for d in dicts[:3]] if tk else []
                out.append({"path": path, "count": len(dicts), "title_key": tk, "keys": sorted(dicts[0])[:14], "sample": titles,
                            "item": {k: (v if not isinstance(v, str) else v[:160]) for k, v in list(dicts[0].items())[:60] if not isinstance(v, (dict, list)) or len(json.dumps(v)) < 300}})
        for i, x in enumerate(node[:3]):
            find_job_lists(x, f"{path}[{i}]", out, depth + 1)
    elif isinstance(node, dict):
        for k, v in list(node.items())[:40]:
            if isinstance(v, (dict, list)):
                find_job_lists(v, f"{path}.{k}", out, depth + 1)
    return out


def _scan(text, found):
    for name, rx in _SIG:
        m = rx.search(text)
        if m and name not in found:
            found[name] = m.group(0)[:140]


def discover_site(browser, site, wait_ms=4500):
    rec = {"company": site["company"], "url": site["url"], "final_url": "", "title": "", "platforms": {}, "api": [], "status": "ok", "note": ""}
    page = browser.new_page(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                            viewport={"width": 1366, "height": 900})
    reqs, apis = [], []

    def on_response(resp):
        try:
            url = resp.url
            reqs.append(url)
            ct = (resp.headers.get("content-type") or "").lower()
            if resp.request.resource_type in ("xhr", "fetch") and "json" in ct and resp.status == 200:
                body = resp.body()
                if 60 < len(body) < 3_000_000:
                    lists = find_job_lists(json.loads(body))
                    if lists:
                        best = max(lists, key=lambda l: l["count"])
                        apis.append({"url": url[:300], "method": resp.request.method, "post_data": (resp.request.post_data or "")[:6000], **best})
        except Exception:
            pass

    page.on("response", on_response)
    try:
        resp = page.goto(site["url"], wait_until="domcontentloaded", timeout=40000)
        page.wait_for_timeout(wait_ms)
        for _ in range(3):
            page.mouse.wheel(0, 3500)
            page.wait_for_timeout(700)
        rec["final_url"] = page.url
        rec["title"] = (page.title() or "")[:120]
        if resp is not None and resp.status in (401, 403, 429):
            rec["status"], rec["note"] = "blocked", f"HTTP {resp.status}"
        html = page.content()
        if rec["status"] == "ok" and _BLOCK.search(rec["title"] + " " + html[:1500]) and len(html) < 20000:
            rec["status"], rec["note"] = "blocked", "access-denied / bot check page - skipped, not bypassed"
        found = {}
        _scan(rec["final_url"], found)
        for u in reqs:
            _scan(u, found)
        _scan(html, found)
        for fr in page.frames[1:6]:
            _scan(fr.url, found)
        rec["platforms"] = found
        rec["api"] = sorted(apis, key=lambda a: -a["count"])[:5]
        links = len(set(re.findall(r'href="([^"]*(?:/job[s]?/|/jobs?\b|/vacanc|/position|/posting|/careers?/[^"]*\d{4,})[^"]*)"', html, re.I)))
        rec["job_like_links"] = links
    except Exception as e:
        rec["status"], rec["note"] = "error", f"{type(e).__name__}: {str(e)[:150]}"
    finally:
        try:
            page.close()
        except Exception:
            pass
    return rec


def run_discovery(sites, out_json, out_xlsx, log=print):
    from playwright.sync_api import sync_playwright
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for i, s in enumerate(sites, 1):
                t0 = time.time()
                r = discover_site(browser, s)
                results.append(r)
                plat = ",".join(r["platforms"]) or "-"
                best = f"api={r['api'][0]['count']} jobs" if r["api"] else ""
                log(f"  [{i}/{len(sites)}] {r['status']:7} {s['company'][:30]:30} {plat[:40]:40} {best}  ({time.time()-t0:.0f}s)")
                if i % 10 == 0:
                    json.dump(results, open(out_json, "w", encoding="utf-8"), indent=1)
        finally:
            browser.close()
    json.dump(results, open(out_json, "w", encoding="utf-8"), indent=1)
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Discovery"
    ws.append(["Company", "URL", "Status", "Platforms found", "Best JSON job list (count)", "Endpoint", "Note"])
    for r in results:
        a = r["api"][0] if r["api"] else None
        ws.append([r["company"], r["url"], r["status"], ", ".join(r["platforms"]), a["count"] if a else "", a["url"] if a else "", r["note"]])
    wb.save(out_xlsx)
    return results
