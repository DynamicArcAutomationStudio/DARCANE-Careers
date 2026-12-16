"""Site adapters. Each ATS adapter talks to the free public JSON endpoint the careers page itself uses.

An adapter is a pair of functions:
    list_fn(http, params, ctx)   -> (jobs, authoritative)
    detail_fn(http, params, job, ctx) -> None  (fills job['description'] etc.)  [optional]

A job is a plain dict: ext_id, title, location, url, description, posted, salary, remote, department,
and optionally weak_title (title came from a link label, fetch detail before judging it).
"""
import html as htmllib
import json
import re
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlparse, urljoin, urldefrag, quote

import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


class HttpError(Exception):
    def __init__(self, msg, status=None):
        super().__init__(msg)
        self.status = status


class Http:
    """requests wrapper: per-host pacing, retries with backoff, honours Retry-After."""

    def __init__(self, timeout=25, delay=0.7, retries=4, workday_delay=2.0):
        self.timeout, self.delay, self.retries, self.wd_delay = timeout, delay, retries, workday_delay
        self._local = threading.local()
        self._last, self._lock = {}, threading.Lock()
        self._cool = {}                      # pacing key -> monotonic time before which nobody may call it

    @property
    def session(self):
        if not hasattr(self._local, "s"):
            s = requests.Session()
            s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                              "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
                              "Upgrade-Insecure-Requests": "1"})
            self._local.s = s
        return self._local.s

    def _key(self, url):
        """Workday tenants on one pod (wd1/wd3/wd5...) share one rate limit, so pace the whole pod together."""
        host = urlparse(url).netloc
        m = re.match(r"[\w-]+\.(wd\d+)\.myworkdayjobs\.com$", host, re.I)
        return (f"workday-{m.group(1).lower()}", self.wd_delay) if m else (host, self.delay)

    def _wait(self, url):
        key, delay = self._key(url)
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._last.get(key, 0) + delay, self._cool.get(key, 0))
            self._last[key] = slot
        if slot > now:
            time.sleep(slot - now)

    def request(self, method, url, **kw):
        kw.setdefault("timeout", self.timeout)
        last = None
        for i in range(self.retries):
            self._wait(url)
            try:
                r = self.session.request(method, url, **kw)
            except requests.RequestException as e:
                last = HttpError(f"{type(e).__name__}: {e}")
                time.sleep(1.5 * (i + 1))
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                ra = r.headers.get("Retry-After", "")
                backoff = 6 * (2 ** i) if r.status_code == 429 else 2 * (2 ** i)     # 429: 6, 12, 24 s ...
                pause = min(int(ra), 60) if ra.isdigit() else backoff
                if r.status_code == 429:     # everybody sharing this limit backs off, not just this thread
                    key = self._key(url)[0]
                    with self._lock:
                        self._cool[key] = max(self._cool.get(key, 0), time.monotonic() + pause)
                time.sleep(pause)
                last = HttpError(f"HTTP {r.status_code} for {url}", r.status_code)
                continue
            if r.status_code >= 400:
                raise HttpError(f"HTTP {r.status_code} for {url}", r.status_code)
            return r
        raise last or HttpError(f"failed: {url}")

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)


# --------------------------------------------------------------------------- helpers
def html_to_text(s):
    if not s:
        return ""
    s = htmllib.unescape(s) if "&lt;" in s[:2000] else s
    return BeautifulSoup(s, "html.parser").get_text(" ", strip=True)


def iso_from_ms(ms):
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).date().isoformat()
    except Exception:
        return ""


class JobList(list):
    """A list of jobs that remembers how many candidates were seen before filtering."""
    total_seen = 0


def clean_text(s):
    """Repair mojibake ('â' dashes), drop unfilled template placeholders like [addressLocality]."""
    s = s or ""
    if "&" in s and re.search(r"&(?:#\d+|#x[0-9a-fA-F]+|[A-Za-z]{2,8});", s):
        s = htmllib.unescape(s)             # &amp; &#39; etc. left in titles by some career sites
    if re.search(r"[âÃ]", s):
        for enc in ("cp1252", "latin-1"):
            try:
                s = s.encode(enc).decode("utf-8")
                break
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
    s = re.sub(r"\[[A-Za-z_]+\]", "", s)
    s = re.sub(r"(\s*,\s*){2,}", ", ", s)
    return s.strip(" ,;")


def job(ext_id, title, **kw):
    d = dict(ext_id=str(ext_id), title=(title or "").strip(), location="", url="", description="",
             posted="", salary="", remote=None, department="", weak_title=False, has_detail=False)
    d.update(kw)
    d["title"] = clean_text(d["title"])
    d["location"] = clean_text(d["location"])
    return d


# --------------------------------------------------------------------------- URL -> ATS detection
BAD_SLUGS = {"embed", "assets", "v1", "static", "js", "img", "images", "api", "www", "help", "support",
             "status", "app", "cdn", "careers", "jobs", "docs", "blog", "login", "legal"}

PATTERNS = {
    "workday": re.compile(r"([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:wday/cxs/[\w-]+/)?(?:[a-z]{2}(?:[-_][A-Za-z]{2})?/)?([\w%.-]+)", re.I),
    "greenhouse": re.compile(r"greenhouse\.io/(?:embed/job_board(?:/js)?\?for=|embed/job_app\?for=)?([\w-]+)", re.I),
    "lever": re.compile(r"jobs\.(eu\.)?lever\.co/([\w.-]+)", re.I),
    "ashby": re.compile(r"jobs\.ashbyhq\.com/([\w%.-]+)", re.I),
    "smartrecruiters": re.compile(r"(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)", re.I),
    "workable": re.compile(r"apply\.workable\.com/([\w-]+)", re.I),
    "recruitee": re.compile(r"([\w-]+)\.recruitee\.com", re.I),
    "eightfold": re.compile(r"https?://([\w.-]+)/careers[^\"'\s<>]*?[?&]domain=([\w.-]+)", re.I),
    "oracle_hcm": re.compile(r"([\w-]+\.fa(?:\.[\w-]+)?\.oraclecloud\.com)(?:/hcmUI/CandidateExperience/[A-Za-z_-]+/sites/([\w-]+))?", re.I),
}
DETECT_ORDER = ["workday", "greenhouse", "lever", "ashby", "smartrecruiters", "workable", "recruitee", "oracle_hcm", "eightfold"]


def match_ats(text, ats):
    """Return adapter params if `text` (a URL or a block of HTML) references this ATS, else None."""
    for m in PATTERNS[ats].finditer(text):
        g = m.groups()
        if ats == "workday":
            tenant, wd, site = g
            if site.lower() in ("wday", "cxs"):
                continue
            return {"tenant": tenant, "wd": wd, "site": site, "host": f"{tenant}.{wd}.myworkdayjobs.com"}
        if ats == "lever":
            if g[1].lower() in BAD_SLUGS:
                continue
            return {"slug": g[1], "eu": bool(g[0])}
        if ats == "oracle_hcm":
            return {"host": g[0].lower(), "site": g[1] or ""}
        if ats == "eightfold":
            return {"host": g[0].lower(), "domain": g[1].lower()}
        slug = g[0]
        if slug.lower() in BAD_SLUGS:
            continue
        return {"slug": slug}
    return None


def _finish_oracle(p, url, html=""):
    """Oracle CE sites usually sit behind the employer's own domain: keep that origin for job links, find the site id."""
    u = urlparse(url)
    if not u.netloc.endswith("oraclecloud.com"):
        p["origin"] = f"{u.scheme}://{u.netloc}"
    if not p.get("site"):
        m = re.search(r"/sites/([\w-]+)", url) or re.search(r"siteNumber[\"'=:\s]+([\w-]+)", html or "")
        p["site"] = m.group(1) if m else ""
    return p


def detect(http, url, forced="auto"):
    """-> (ats_name, params). Looks at the URL first, then at the HTML for embedded ATS widgets."""
    forced = (forced or "auto").strip().lower()
    if forced in ("generic", "playwright", "jsonapi", "adecco"):
        return forced, {"url": url}
    if forced == "phenom":
        return forced, _phenom_params(url)
    if forced == "radancy":
        return forced, _radancy_params(url)
    if forced == "icims":
        return forced, _icims_params(url)
    if forced == "sf_rmk":
        return forced, _rmk_params(url)
    if forced != "auto":
        if forced not in PATTERNS:
            raise ValueError(f"unknown Type '{forced}'")
        p = match_ats(url, forced)
        if not p and forced in ("oracle_hcm", "eightfold"):
            p = match_ats(http.get(url).text, forced)
            if p:
                return forced, (_finish_oracle(p, url) if forced == "oracle_hcm" else p)
        if not p:
            raise ValueError(f"URL does not look like a {forced} board")
        return forced, _finish_oracle(p, url) if forced == "oracle_hcm" else p
    for ats in DETECT_ORDER:
        p = match_ats(url, ats)
        if p:
            return ats, (_finish_oracle(p, url) if ats == "oracle_hcm" else p)
    if re.search(r"^https?://[^/]+\.icims\.com(/|$)", url, re.I):
        return "icims", _icims_params(url)
    html = http.get(url).text
    for ats in DETECT_ORDER:
        p = match_ats(html, ats)
        if p:
            return ats, (_finish_oracle(p, url, html) if ats == "oracle_hcm" else p)
    if 'id="search-results-list"' in html or "tmpwebeng" in html:
        return "radancy", _radancy_params(url)
    if "phApp.ddo" in html or re.search(r"//cdn\.phenompeople\.com/", html):
        return "phenom", _phenom_params(url)
    if re.search(r"jobTitle-link|startrow=\d+", html) and re.search(r"/job/[^\"'<>\s]+/\d+/", html):
        return "sf_rmk", _rmk_params(url)
    return "generic", {"url": url}


# --------------------------------------------------------------------------- Greenhouse
def gh_list(http, p, ctx):
    r = http.get(f"https://boards-api.greenhouse.io/v1/boards/{p['slug']}/jobs", params={"content": "true"})
    out = []
    for j in r.json().get("jobs", []):
        desc = html_to_text(j.get("content", ""))
        out.append(job(j["id"], j.get("title"), location=(j.get("location") or {}).get("name", ""),
                       url=j.get("absolute_url", ""), description=desc, has_detail=bool(desc),
                       posted=(j.get("updated_at") or "")[:10],
                       department=", ".join(d.get("name", "") for d in j.get("departments", []) or [])))
    return out, True


# --------------------------------------------------------------------------- Lever
def lever_list(http, p, ctx):
    host = "api.eu.lever.co" if p.get("eu") else "api.lever.co"
    r = http.get(f"https://{host}/v0/postings/{p['slug']}", params={"mode": "json"})
    out = []
    for j in r.json():
        cats = j.get("categories") or {}
        desc = j.get("descriptionPlain") or html_to_text(j.get("description", ""))
        for l in j.get("lists") or []:
            desc += " " + (l.get("text") or "") + " " + html_to_text(l.get("content", ""))
        sal = j.get("salaryRange") or {}
        salary = f"{sal.get('min','')}-{sal.get('max','')} {sal.get('currency','')}".strip("- ") if sal else ""
        wt = (j.get("workplaceType") or "").lower()
        out.append(job(j["id"], j.get("text"), location=cats.get("location", "") or "", url=j.get("hostedUrl", ""),
                       description=desc, has_detail=True, posted=iso_from_ms(j.get("createdAt")),
                       department=cats.get("team", "") or "", salary=salary if sal else "",
                       remote=True if wt == "remote" else None))
    return out, True


# --------------------------------------------------------------------------- Ashby
def ashby_list(http, p, ctx):
    r = http.get(f"https://api.ashbyhq.com/posting-api/job-board/{p['slug']}", params={"includeCompensation": "true"})
    out = []
    for j in r.json().get("jobs", []):
        if j.get("isListed") is False:
            continue
        comp = (j.get("compensation") or {}).get("compensationTierSummary", "")
        loc = j.get("location", "") or ""
        sec = [s.get("location") if isinstance(s, dict) else s for s in (j.get("secondaryLocations") or [])]
        if sec:
            loc = "; ".join([loc] + [s for s in sec if s])
        desc = j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", ""))
        out.append(job(j["id"], j.get("title"), location=loc, url=j.get("jobUrl", ""), description=desc,
                       has_detail=True, posted=(j.get("publishedAt") or "")[:10], salary=comp,
                       department=j.get("department", "") or "",
                       remote=True if (j.get("isRemote") or (j.get("workplaceType") or "").lower() == "remote") else None))
    return out, True


# --------------------------------------------------------------------------- Workday
def wd_base(p):
    return f"https://{p['host']}/wday/cxs/{p['tenant']}/{p['site']}"


def wd_list(http, p, ctx):
    queries = ctx.get("workday_search_terms") or [""]
    cap = ctx.get("max_jobs_per_site", 1500)
    seen, out, all_ok = {}, [], True
    for q in queries:
        offset = 0
        try:
            while offset < cap:
                r = http.post(wd_base(p) + "/jobs", json={"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": q})
                data = r.json()
                postings = data.get("jobPostings", []) or []
                for j in postings:
                    path = j.get("externalPath")
                    if not path or path in seen:
                        continue
                    seen[path] = 1
                    out.append(job(path, j.get("title"), location=j.get("locationsText", ""),
                                   url=f"https://{p['host']}/{p['site']}{path}", posted=j.get("postedOn", "") or ""))
                offset += 20
                if not postings or offset >= data.get("total", 0):
                    break
        except HttpError:
            all_ok = False
            if not out:
                raise
    return out, all_ok


def wd_detail(http, p, j, ctx):
    info = http.get(wd_base(p) + j["ext_id"]).json().get("jobPostingInfo", {})
    j["description"] = html_to_text(info.get("jobDescription", ""))
    j["location"] = info.get("location") or j["location"]
    if (info.get("remoteType") or "").lower().startswith("remote"):
        j["remote"] = True
    j["posted"] = info.get("startDate") or j["posted"]
    j["has_detail"] = True


# --------------------------------------------------------------------------- SmartRecruiters
def sr_list(http, p, ctx):
    out, offset = [], 0
    while offset < ctx.get("max_jobs_per_site", 1500):
        data = http.get(f"https://api.smartrecruiters.com/v1/companies/{p['slug']}/postings",
                        params={"limit": 100, "offset": offset}).json()
        items = data.get("content", []) or []
        for j in items:
            loc = j.get("location") or {}
            out.append(job(j["id"], j.get("name"),
                           location=", ".join(x for x in [loc.get("city"), loc.get("region"), loc.get("country", "").upper()] if x),
                           url=f"https://jobs.smartrecruiters.com/{p['slug']}/{j['id']}",
                           posted=(j.get("releasedDate") or "")[:10], remote=True if loc.get("remote") else None,
                           department=(j.get("department") or {}).get("label", "")))
        offset += 100
        if not items or offset >= data.get("totalFound", 0):
            break
    return out, True


def sr_detail(http, p, j, ctx):
    d = http.get(f"https://api.smartrecruiters.com/v1/companies/{p['slug']}/postings/{j['ext_id']}").json()
    secs = (d.get("jobAd") or {}).get("sections") or {}
    j["description"] = " ".join(html_to_text((secs.get(k) or {}).get("text", ""))
                                for k in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"))
    j["has_detail"] = True


# --------------------------------------------------------------------------- Workable
def wk_list(http, p, ctx):
    out, token = [], None
    for _ in range(60):
        body = {"query": "", "location": [], "department": [], "worktype": [], "remote": []}
        if token:
            body["token"] = token
        d = http.post(f"https://apply.workable.com/api/v3/accounts/{p['slug']}/jobs", json=body).json()
        for j in d.get("results", []) or []:
            loc = j.get("location") or {}
            out.append(job(j["shortcode"], j.get("title"),
                           location=", ".join(x for x in [loc.get("city"), loc.get("region"), loc.get("country")] if x),
                           url=f"https://apply.workable.com/{p['slug']}/j/{j['shortcode']}/",
                           posted=(j.get("published") or "")[:10],
                           remote=True if (j.get("remote") or j.get("workplace") == "remote") else None,
                           department=", ".join(j.get("department") or []) if isinstance(j.get("department"), list) else (j.get("department") or "")))
        token = d.get("nextPage")
        if not token:
            break
    return out, True


def wk_detail(http, p, j, ctx):
    d = http.get(f"https://apply.workable.com/api/v2/accounts/{p['slug']}/jobs/{j['ext_id']}").json()
    j["description"] = " ".join(html_to_text(d.get(k, "")) for k in ("description", "requirements", "benefits"))
    j["has_detail"] = True


# --------------------------------------------------------------------------- Recruitee
def rc_list(http, p, ctx):
    d = http.get(f"https://{p['slug']}.recruitee.com/api/offers/").json()
    out = []
    for j in d.get("offers", []) or []:
        desc = html_to_text(j.get("description", "")) + " " + html_to_text(j.get("requirements", ""))
        out.append(job(j["id"], j.get("title"), location=j.get("location", "") or "", url=j.get("careers_url", ""),
                       description=desc, has_detail=True, posted=(j.get("published_at") or "")[:10],
                       department=j.get("department", "") or "", remote=True if j.get("remote") else None))
    return out, True


# --------------------------------------------------------------------------- Oracle Cloud HCM (Candidate Experience)
def _oracle_url(p, endpoint, finder, extra=""):
    from urllib.parse import quote
    return (f"https://{p['host']}/hcmRestApi/resources/latest/{endpoint}?onlyData=true{extra}"
            f"&finder={quote(finder, safe=';,=')}")


def _oracle_site(http, p):
    if p.get("site"):
        return p["site"]
    try:
        d = http.get(f"https://{p['host']}/hcmRestApi/resources/latest/recruitingCESites?onlyData=true").json()
        for it in d.get("items", []):
            if it.get("SiteNumber"):
                return it["SiteNumber"]
    except Exception:
        pass
    return "CX_1"


def oracle_list(http, p, ctx):
    site = _oracle_site(http, p)
    p["site"] = site
    cap = ctx.get("max_jobs_per_site", 1500)
    limit, seen, out, all_ok = 25, {}, [], True
    for q in (ctx.get("workday_search_terms") or [""]):
        offset = 0
        try:
            while offset < cap:
                kw = f',keyword="{q}"' if q else ""
                finder = f"findReqs;siteNumber={site},limit={limit},offset={offset}{kw},sortBy=POSTING_DATES_DESC"
                d = http.get(_oracle_url(p, "recruitingCEJobRequisitions", finder, "&expand=requisitionList.secondaryLocations")).json()
                first = (d.get("items") or [{}])[0]
                reqs = first.get("requisitionList") or []
                for r in reqs:
                    jid = str(r.get("Id", ""))
                    if not jid or jid in seen:
                        continue
                    seen[jid] = 1
                    locs = [r.get("PrimaryLocation") or ""] + [s.get("Name") or s.get("LocationName") or "" for s in r.get("secondaryLocations") or [] if isinstance(s, dict)]
                    url = f"https://{p['host']}/hcmUI/CandidateExperience/en/sites/{site}/job/{jid}"
                    out.append(job(jid, r.get("Title"), location="; ".join(l for l in locs if l), url=url,
                                   posted=(r.get("PostedDate") or "")[:10], department=r.get("Organization") or r.get("JobFamily") or "",
                                   remote=True if r.get("WorkplaceTypeCode") == "ORA_REMOTE" else None))
                offset += limit
                if not reqs or offset >= first.get("TotalJobsCount", 0):
                    break
        except HttpError:
            all_ok = False
            if not out:
                raise
    return out, all_ok


def oracle_detail(http, p, j, ctx):
    finder = f'ById;Id="{j["ext_id"]}",siteNumber={p["site"]}'
    d = http.get(_oracle_url(p, "recruitingCEJobRequisitionDetails", finder, "&expand=all")).json()
    it = (d.get("items") or [{}])[0]
    j["description"] = " ".join(html_to_text(it.get(k, "")) for k in
                                ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr"))
    if it.get("PrimaryLocation"):
        j["location"] = it["PrimaryLocation"]
    if it.get("WorkplaceTypeCode") == "ORA_REMOTE":
        j["remote"] = True
    j["has_detail"] = True


# --------------------------------------------------------------------------- Eightfold (Microsoft, PayPal, ...)
def _ef_date(ts):
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).date().isoformat()
    except Exception:
        return ""


def ef_list(http, p, ctx):
    base = f"https://{p['host']}"
    pages = max(1, min(6, ctx.get("max_jobs_per_site", 1500) // 10))
    seen, out, all_ok = {}, [], True
    for q in (ctx.get("workday_search_terms") or [""]):
        start = 0
        try:
            for _ in range(pages):
                d = http.get(f"{base}/api/pcsx/search", params={"domain": p["domain"], "query": q, "start": start},
                             headers={"Accept": "application/json"}).json().get("data") or {}
                ps = d.get("positions") or []
                for x in ps:
                    jid = str(x.get("id", ""))
                    if not jid or jid in seen:
                        continue
                    seen[jid] = 1
                    out.append(job(jid, x.get("name"), location="; ".join(x.get("locations") or []),
                                   url=f"{base}{x.get('positionUrl') or '/careers/job/' + jid}?domain={p['domain']}",
                                   posted=_ef_date(x.get("postedTs") or x.get("creationTs")), department=x.get("department") or "",
                                   remote=True if (x.get("workLocationOption") or "").lower() == "remote" else None))
                start += len(ps)
                if not ps or start >= d.get("count", 0):
                    break
        except HttpError:
            all_ok = False
            if not out:
                raise
    return out, False        # results are search-limited, so never use them to mark jobs closed


def ef_detail(http, p, j, ctx):
    d = http.get(f"https://{p['host']}/api/pcsx/position_details",
                 params={"position_id": j["ext_id"], "domain": p["domain"], "hl": "en"}, headers={"Accept": "application/json"}).json().get("data") or {}
    j["description"] = html_to_text(d.get("jobDescription", ""))
    j["has_detail"] = True


# --------------------------------------------------------------------------- SuccessFactors career sites (RMK): /search/?q=..&startrow=25
def _rmk_params(url):
    u = urlparse(url)
    return {"base": f"{u.scheme}://{u.netloc}"}


def _rmk_date(s):
    for fmt in ("%b %d, %Y", "%d %b %Y", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s.strip(), fmt).date().isoformat()
        except Exception:
            pass
    return ""


def rmk_list(http, p, ctx):
    base = p["base"]
    pages = max(1, min(6, ctx.get("max_jobs_per_site", 1500) // 25))
    seen, out, all_ok = {}, [], True
    for q in (ctx.get("workday_search_terms") or [""]):
        start = 0
        try:
            for _ in range(pages):
                html = http.get(f"{base}/search/", params={"q": q, "startrow": start, "sortColumn": "referencedate", "sortDirection": "desc"}).text
                soup = BeautifulSoup(html, "html.parser")
                rows = soup.select("tr.data-row")
                for tr in rows:
                    a = tr.select_one("a.jobTitle-link") or tr.find("a", href=re.compile(r"/job/"))
                    if not a:
                        continue
                    href = urljoin(base + "/", a["href"])
                    m = re.search(r"/(\d+)/?$", href.split("?")[0])
                    jid = m.group(1) if m else href
                    if jid in seen:
                        continue
                    seen[jid] = 1
                    cells = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
                    loc = cells[2] if len(cells) > 2 else ""
                    out.append(job(jid, a.get_text(" ", strip=True), location=loc, url=href,
                                   posted=_rmk_date(cells[3]) if len(cells) > 3 else "", department=cells[1] if len(cells) > 1 else "",
                                   weak_title=False))
                start += 25
                m = re.search(r"of\s+(\d[\d,]*)", soup.get_text(" ", strip=True)[:3000])
                total = int(m.group(1).replace(",", "")) if m else 0
                if not rows or start >= total:
                    break
        except HttpError:
            all_ok = False
            if not out:
                raise
    return out, False



# --------------------------------------------------------------------------- Generic (JSON-LD JobPosting / links)
JOB_LINK = re.compile(r"/(jobs?|careers?|positions?|openings?|vacanc\w*|requisitions?|opportunit\w*|postings?|roles?)/([^/?#]+)", re.I)
NOT_A_JOB = {"search", "index", "all", "list", "students", "benefits", "culture", "teams", "locations", "life", "faq",
             "alerts", "login", "register", "saved", "category", "categories", "open", "apply", "home", "overview",
             "early-careers", "university", "internships", "diversity", "why-join-us", "join-us", "our-culture"}


def _walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def _s(v):
    return v.get("name", "") if isinstance(v, dict) else (v or "") if isinstance(v, str) else ""


def _ld_job(n, base):
    locs, remote = [], None
    jl = n.get("jobLocation")
    for l in (jl if isinstance(jl, list) else [jl] if jl else []):
        a = (l or {}).get("address") or {}
        if isinstance(a, str):
            locs.append(a)
        else:
            locs.append(", ".join(x for x in [_s(a.get("addressLocality")), _s(a.get("addressRegion")), _s(a.get("addressCountry"))] if x))
    if str(n.get("jobLocationType", "")).upper() == "TELECOMMUTE":
        remote = True
        reqs = n.get("applicantLocationRequirements")
        for r in (reqs if isinstance(reqs, list) else [reqs] if reqs else []):
            nm = _s(r)
            if nm:
                locs.append(nm)
    sal = ""
    bs = n.get("baseSalary")
    if isinstance(bs, dict):
        v = bs.get("value") if isinstance(bs.get("value"), dict) else {}
        lo, hi = v.get("minValue"), v.get("maxValue") or v.get("value")
        if lo or hi:
            sal = f"{lo or ''}-{hi or ''} {bs.get('currency', '')} {v.get('unitText', '')}".strip()
    ident = n.get("identifier")
    ident = ident.get("value") if isinstance(ident, dict) else ident
    url = n.get("url") or base
    return job(ident or url, n.get("title") or n.get("name"), location="; ".join(l for l in locs if l),
               url=urljoin(base, url) if isinstance(url, str) else base,
               description=html_to_text(n.get("description", "")), has_detail=True,
               posted=str(n.get("datePosted", ""))[:10], salary=sal, remote=remote,
               department=_s(n.get("occupationalCategory")) if isinstance(n.get("occupationalCategory"), (str, dict)) else "")


def parse_jsonld_jobs(html, base):
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for tag in soup.find_all("script", type=lambda t: t and "ld+json" in t):
        try:
            data = json.loads(tag.string or tag.get_text() or "")
        except Exception:
            continue
        for n in _walk(data):
            t = n.get("@type")
            if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
                out.append(_ld_job(n, base))
    return out


def candidate_links(html, base, limit):
    soup = BeautifulSoup(html, "html.parser")
    host = urlparse(base).netloc.split(":")[0]
    root = ".".join(host.split(".")[-2:])
    seen, out = set(), []
    for a in soup.find_all("a", href=True):
        href = urldefrag(urljoin(base, a["href"]))[0]
        u = urlparse(href)
        if u.scheme not in ("http", "https") or not u.netloc.split(":")[0].endswith(root):
            continue
        m = JOB_LINK.search(u.path)
        if not m or m.group(2).lower() in NOT_A_JOB or href.rstrip("/") == base.rstrip("/"):
            continue
        if href in seen:
            continue
        seen.add(href)
        text = a.get_text(" ", strip=True)
        out.append((href, text))
        if len(out) >= limit:
            break
    return out


GENERIC_SEGS = {"jobs", "job", "careers", "career", "positions", "position", "openings", "opening", "vacancies",
                "vacancy", "postings", "posting", "roles", "role", "opportunities", "opportunity", "en", "us", "en-us"}


def _slug_title(url):
    segs = [x for x in urlparse(url).path.split("/") if x]
    for seg in reversed(segs):
        t = re.sub(r"[-_+]+", " ", re.sub(r"\.\w{2,4}$", "", seg)).strip()
        if re.search(r"[A-Za-z]{3}", t) and seg.lower() not in NOT_A_JOB | GENERIC_SEGS:
            return re.sub(r"\s+", " ", re.sub(r"\b\d+\b", "", t)).strip()
    return ""


def sitemap_job_urls(http, base, max_urls=3000):
    """Job-looking URLs from robots.txt / sitemap.xml (one level of sitemap indexes)."""
    import gzip
    u = urlparse(base)
    root = f"{u.scheme}://{u.netloc}"
    maps = []
    try:
        maps = re.findall(r"(?im)^sitemap:\s*(\S+)", http.get(root + "/robots.txt").text)
    except Exception:
        pass
    queue, urls, fetched = (maps[:5] or [root + "/sitemap.xml"]), [], 0
    domain = ".".join(u.netloc.split(":")[0].split(".")[-2:])
    while queue and fetched < 12 and len(urls) < max_urls:
        sm = queue.pop(0)
        fetched += 1
        try:
            data = http.get(sm).content
            if sm.endswith(".gz"):
                data = gzip.decompress(data)
            text = data.decode("utf-8", "ignore")
        except Exception:
            continue
        locs = [htmllib.unescape(x) for x in re.findall(r"<loc>\s*(.*?)\s*</loc>", text, re.S)]
        if "<sitemapindex" in text:
            kids = [l for l in locs if re.search(r"job|career|position|vacanc|opening|posting", l, re.I)] or locs[:3]
            queue = kids[:6] + queue
            continue
        for l in locs:
            p = urlparse(l)
            m = JOB_LINK.search(p.path)
            if m and m.group(2).lower() not in NOT_A_JOB and p.netloc.split(":")[0].endswith(domain):
                urls.append(l)
    return list(dict.fromkeys(urls))


_pw_lock = threading.Lock()


def render(url):
    """Render a JavaScript page with Playwright (optional dependency)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise HttpError("playwright is not installed (pip install playwright && playwright install chromium)")
    with _pw_lock, sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            pg = b.new_page(user_agent=UA)
            pg.goto(url, wait_until="domcontentloaded", timeout=45000)
            pg.wait_for_timeout(4000)
            for _ in range(5):
                pg.mouse.wheel(0, 4000)
                pg.wait_for_timeout(700)
            return pg.content()
        finally:
            b.close()


_GENERIC_ANCHOR = re.compile(r"^(apply|apply now|view|view job|view details|details|read more|learn more|more|see more|job details|open)$", re.I)


def _guess_title(href, text):
    t = (text or "").strip()
    if len(t) >= 8 and not _GENERIC_ANCHOR.match(t):
        return t
    return _slug_title(href)


_LOCALE_PREFIX = re.compile(r"^https?://[^/]+/((?:[a-z]{2}|global|mea|emea|apac)/[a-z]{2}(?:[-_][a-z]{2})?)(?=/)", re.I)


def dedupe_locales(jobs):
    """The same posting is often linked once per language path (/cn/zh/, /fr/fr/, /global/en/).
    Where jobs share a title and differ only by that locale prefix, keep one, preferring English."""
    groups, order = {}, []
    for j in jobs:
        key = (j["title"] or "").strip().lower()
        m = _LOCALE_PREFIX.match(j.get("url") or "")
        if not key or not m:
            order.append(j)
            continue
        groups.setdefault(key, []).append((m.group(1).lower(), j))
        order.append(("G", key))
    out, done = [], set()
    for x in order:
        if isinstance(x, tuple):
            key = x[1]
            if key in done:
                continue
            done.add(key)
            items = groups[key]
            if len({pre for pre, _ in items}) == len(items) and len(items) > 1:
                def rank(it):
                    pre = it[0]
                    return (0 if pre.endswith("/en") or pre.endswith("/en-us") else 1)
                out.append(sorted(items, key=rank)[0][1])
            else:
                out.extend(j for _, j in items)
        else:
            out.append(x)
    return out


def _generic(http, p, ctx, use_browser):
    url = p["url"]
    html = render(url) if use_browser else http.get(url).text
    direct = parse_jsonld_jobs(html, url)
    if direct:
        return direct, False
    plausible = ctx.get("plausible") or (lambda t: True)
    cap = ctx.get("generic_max_links", 40)
    good, unknown, seen = [], [], set()

    def consider(href, text):
        if href in seen:
            return
        seen.add(href)
        guess = _guess_title(href, text)
        j = job(href, guess or text, url=href, weak_title=True)
        if not guess:
            unknown.append(j)               # cannot judge from the link; keep as a lower-priority candidate
        elif plausible(guess):
            good.append(j)

    for href, text in candidate_links(html, url, 400):
        consider(href, text)
    if len(good) < cap:                     # supplement with the site's sitemap (full list, not just page one)
        try:
            for href in sitemap_job_urls(http, url):
                consider(href, "")
        except Exception:
            pass
    out = JobList(dedupe_locales(good + unknown)[:cap])
    out.total_seen = len(seen)
    return out, False


def generic_list(http, p, ctx):
    return _generic(http, p, ctx, False)


def playwright_list(http, p, ctx):
    return _generic(http, p, ctx, True)


def generic_detail(http, p, j, ctx):
    html = http.get(j["url"]).text
    found = parse_jsonld_jobs(html, j["url"])
    if found:
        f = found[0]
        for k in ("title", "location", "description", "posted", "salary", "department"):
            if f.get(k):
                j[k] = f[k]
        if f.get("remote"):
            j["remote"] = True
        j["has_detail"] = True
        j["weak_title"] = False
        return
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    if h1 and h1.get_text(strip=True):
        j["title"] = h1.get_text(" ", strip=True)[:200]
    for t in soup(["script", "style", "nav", "header", "footer"]):
        t.decompose()
    body = soup.find("main") or soup.find("article") or soup.body or soup
    j["description"] = body.get_text(" ", strip=True)[:8000]
    j["has_detail"] = True
    j["no_structured_data"] = True


# --------------------------------------------------------------------------- generic JSON job-list API ("jsonapi")
_TITLE_K = ("title", "jobtitle", "job_title", "positionname", "name", "posting_title", "jobopeningname")
_URL_K = ("absolute_url", "apply_job_url", "applyurl", "jobposturl", "joburl", "url", "link", "field_ad_url", "path")
_ID_K = ("id", "_id", "jobid", "job_id", "requisitionid", "externalid", "reqid", "nid", "slug")
_DATE_K = ("posteddate", "postedat", "date_posted", "created", "createdat", "publishdate", "date_updated", "updated_at", "date")
_DESC_K = ("description_stripped", "description", "descriptiontext", "summary", "job_description", "clientjobdescription", "responsibilities")


def _pick(d, keys):
    low = {k.lower(): k for k in d}
    for k in keys:
        if k in low and d[low[k]] not in (None, "", []):
            return d[low[k]]
    return None


def _best_list(node, depth=0):
    """Largest array of job-like dicts inside a JSON value."""
    best = []
    if isinstance(node, list):
        dicts = [x for x in node if isinstance(x, dict)]
        if dicts and any(_pick(d, _TITLE_K) for d in dicts[:3]):
            best = dicts
        for x in node[:2]:
            c = _best_list(x, depth + 1)
            if len(c) > len(best):
                best = c
    elif isinstance(node, dict) and depth < 5:
        for v in list(node.values())[:40]:
            if isinstance(v, (dict, list)):
                c = _best_list(v, depth + 1)
                if len(c) > len(best):
                    best = c
    return best


def _loc_text(d):
    parts = []
    for k, v in d.items():
        kl = k.lower()
        if any(w in kl for w in ("location", "city", "country", "region")) and isinstance(v, (str, int)) and str(v).strip() and "id" not in kl.split("_"):
            parts.append(str(v).strip())
        elif any(w in kl for w in ("location", "city")) and isinstance(v, list):
            parts += [str(x.get("name") or x.get("city") or x) if isinstance(x, dict) else str(x) for x in v]
        elif "location" in kl and isinstance(v, dict):
            parts.append(", ".join(str(x) for x in v.values() if isinstance(x, str)))
    seen, out = set(), []
    for p in parts:
        if p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return "; ".join(out)[:200]


def jsonapi_list(http, p, ctx):
    """URL is a public JSON endpoint that lists jobs. Use {page} (1-based) or {page0} (0-based) where the page number goes."""
    tmpl, out, seen = p["url"], [], set()
    post_body = None
    if tmpl.upper().startswith("POST "):       # "POST https://host/api/jobs?page={page} | {json body}"
        tmpl, _, body_txt = tmpl[5:].partition(" | ")
        post_body = json.loads(body_txt.strip() or "{}")
        tmpl = tmpl.strip()
    paged = "{page" in tmpl
    for n in range(0, 60 if paged else 1):
        url = tmpl.replace("{page0}", str(n)).replace("{page}", str(n + 1))
        base = urlparse(url)
        data = http.post(url, json=post_body, headers={"Accept": "application/json"}).json() if post_body is not None else http.get(url).json()
        items = _best_list(data)
        new = 0
        for d in items:
            title = _pick(d, _TITLE_K)
            jid = _pick(d, _ID_K) or _pick(d, _URL_K) or title
            if not title or str(jid) in seen:
                continue
            seen.add(str(jid))
            new += 1
            link = str(_pick(d, _URL_K) or "")
            if link.startswith("/"):
                link = f"{base.scheme}://{base.netloc}{link}"
            desc = html_to_text(str(_pick(d, _DESC_K) or ""))
            out.append(job(jid, str(title), location=_loc_text(d), url=link or url, description=desc, has_detail=len(desc) > 200,
                           posted=str(_pick(d, _DATE_K) or "")[:10]))
        if not new or len(out) >= ctx.get("max_jobs_per_site", 1500):
            break
    return out, True


# --------------------------------------------------------------------------- Phenom People career sites ("phenom")
# Many large employers (ITW, DuPont, Roche, Aerotek ...) run Phenom. The search page embeds its first results in
# `phApp.ddo` and every further page comes from POST <site>/widgets with ddoKey "refineSearch".
_PH_LOCALE = re.compile(r"^/((?:[a-z]{2}|global|mea|emea|apac))/([a-z]{2}(?:[-_][a-z]{2})?)(?=/|$)", re.I)


def _phenom_params(url):
    u = urlparse(url)
    m = _PH_LOCALE.match(u.path or "")
    return {"base": f"{u.scheme}://{u.netloc}", "cc": m.group(1).lower() if m else "us", "lang": m.group(2).lower() if m else "en"}


def _phenom_ddo(html):
    m = re.search(r"phApp\.ddo\s*=\s*", html or "")
    if not m:
        return {}
    try:
        return json.JSONDecoder().raw_decode(html, m.end())[0]
    except ValueError:
        return {}


def _phenom_job(x, p):
    seq = str(x.get("jobSeqNo") or x.get("jobId") or "")
    if not seq or not x.get("title"):
        return None
    loc = x.get("location") or ""
    if not loc:
        loc = ", ".join(str(v) for v in (x.get("city"), x.get("state"), x.get("country")) if v)
    ml = x.get("multi_location")
    if isinstance(ml, list) and ml and all(isinstance(v, str) for v in ml):
        loc = "; ".join(dict.fromkeys([loc] + ml)) if loc else "; ".join(ml)
    slug = re.sub(r"[^A-Za-z0-9]+", "-", x["title"]).strip("-")
    return job(seq, x["title"], location=loc, url=f"{p['base']}/{p['cc']}/{p['lang']}/job/{seq}/{slug}",
               description=html_to_text(x.get("descriptionTeaser") or ""), posted=str(x.get("postedDate") or "")[:10],
               department=str(x.get("category") or ""))


def phenom_list(http, p, ctx):
    page_url = f"{p['base']}/{p['cc']}/{p['lang']}/search-results"
    html = http.get(page_url).text
    ddo = _phenom_ddo(html)
    eager = ddo.get("eagerLoadRefineSearch") or {}
    raw = list((eager.get("data") or {}).get("jobs") or [])
    total = int(eager.get("totalHits") or eager.get("hits") or 0)
    ref = re.search(r'"refNum"\s*:\s*"([^"]+)"', html)
    pid = re.search(r'"pageId"\s*:\s*"([^"]+)"', html)
    cap = ctx.get("max_jobs_per_site", 1500)
    complete = True
    exhausted = bool(raw) and len(raw) >= total
    if (len(raw) < total or not raw) and len(raw) < cap:      # also ask when the page embedded nothing
        for _ in range(200):
            body = {"lang": f"{p['lang']}_{p['cc'] if len(p['cc']) == 2 else 'us'}", "deviceType": "desktop",
                    "country": p["cc"] if len(p["cc"]) == 2 else "us", "pageName": "search-results", "ddoKey": "refineSearch",
                    "sortBy": "", "subsearch": "", "from": len(raw), "jobs": True, "counts": True, "all_fields": [],
                    "size": 50, "clearAll": False, "jdsource": "facets", "isSliderEnable": False, "siteType": "external",
                    "keywords": "", "global": True, "selected_fields": {}, "locationData": {}}
            if ref:
                body["refNum"] = ref.group(1)
            if pid:
                body["pageId"] = pid.group(1)
            try:
                d = http.post(f"{p['base']}/widgets", json=body, headers={"Accept": "application/json", "Referer": page_url}).json()
            except HttpError:
                if not raw:
                    raise
                complete = False
                break
            rs = d.get("refineSearch") or {}
            got = (rs.get("data") or {}).get("jobs") or []
            total = int(rs.get("totalHits") or total or 0)
            if not got:
                exhausted = bool(raw)
                break
            raw.extend(got)
            if len(raw) >= total:
                exhausted = True
            if exhausted or len(raw) >= cap:
                break
    out, seen = [], set()
    for x in raw:
        j = _phenom_job(x, p)
        if j and j["ext_id"] not in seen:
            seen.add(j["ext_id"])
            out.append(j)
    if not out and total:
        raise HttpError("Phenom: job list found but no jobs could be read (site layout changed?)")
    return out, bool(complete and out and exhausted and len(raw) < cap)


# --------------------------------------------------------------------------- Radancy / TalentBrew career sites ("radancy")
# Sanofi, 3M and many others: server-rendered results at <site>/<lang>/search-jobs, 15 per page, ?p=N for further pages.
def _radancy_params(url):
    u = urlparse(url)
    m = re.match(r"^/([a-z]{2}(?:[-_][a-z]{2})?)(?=/|$)", u.path or "", re.I)
    return {"base": f"{u.scheme}://{u.netloc}", "lang": m.group(1).lower() if m else ""}


def _radancy_parse(html, base):
    soup = BeautifulSoup(html or "", "html.parser")
    out = []
    for a in soup.find_all("a", href=True):
        jid = a.get("data-job-id") or ""
        href = a["href"]
        if not jid and not (re.search(r"/job/", href) and a.find(["h2", "h3"])):
            continue
        h = a.find(["h2", "h3"])
        title = (h.get_text(" ", strip=True) if h else a.get_text(" ", strip=True)).strip()
        loc = a.find(class_=re.compile(r"job-location|location", re.I))
        if not title:
            continue
        out.append(job(jid or href, title, location=loc.get_text(" ", strip=True) if loc else "", url=urljoin(base, href)))
    return out


def radancy_list(http, p, ctx):
    base, lang = p["base"], p["lang"]
    cap = ctx.get("max_jobs_per_site", 1500)
    out, seen = [], set()
    ended = False
    for page in range(1, 201):
        url = f"{base}{'/' + lang if lang else ''}/search-jobs" + (f"?p={page}" if page > 1 else "")
        try:
            html = http.get(url).text
        except HttpError:
            if not out:
                raise
            break
        new = 0
        for j in _radancy_parse(html, base):
            if j["ext_id"] not in seen:
                seen.add(j["ext_id"])
                out.append(j)
                new += 1
        if not new:
            ended = bool(out)
            break
        if len(out) >= cap:
            break
    if not out:
        raise HttpError("Radancy: no jobs could be read from the search page (site layout different?)")
    return out, bool(ended and len(out) < cap)


# --------------------------------------------------------------------------- iCIMS career sites ("icims")
# <host>.icims.com/jobs/search?ss=1&in_iframe=1&pr=N serves the job list as plain HTML (pr = page number from 0).
def _icims_params(url):
    u = urlparse(url)
    return {"base": f"{u.scheme}://{u.netloc}"}


def _icims_parse(html, base):
    soup = BeautifulSoup(html or "", "html.parser")
    out = []
    for a in soup.find_all("a", href=True):
        m = re.search(r"/jobs/(\d+)/([^/?#]*)/job", a["href"])
        if not m:
            continue
        h = a.find(["h2", "h3", "h4"])
        title = (h.get_text(" ", strip=True) if h else a.get_text(" ", strip=True)).strip()
        title = re.sub(r"^\s*(Job\s+)?Title\s*[:\-]?\s*", "", title, flags=re.I)
        if not title:
            continue
        row = a.find_parent(class_=re.compile(r"\brow\b", re.I)) or a.parent
        loc = ""
        for lab in (row.find_all(class_="field-label") if row else []):
            if re.search(r"locations?", lab.get_text(" ", strip=True), re.I):
                nxt = lab.find_next_sibling("span")
                loc = nxt.get_text(" ", strip=True) if nxt else ""
                break
        url = urljoin(base, a["href"].split("?")[0])
        out.append(job(m.group(1), title, location=loc, url=url))
    return out


def render_icims(url):
    """iCIMS refuses plain requests for the list; its public page loads the list in an iframe. Open the page and return the iframe's HTML."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise HttpError("playwright is not installed (pip install playwright && playwright install chromium)")
    with _pw_lock, sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            pg = b.new_page(user_agent=UA)
            pg.goto(url, wait_until="domcontentloaded", timeout=45000)
            try:
                pg.wait_for_selector("iframe", state="attached", timeout=20000)
            except Exception:  # noqa: S110 - handled below: no frame means we return the page itself
                pass
            pg.wait_for_timeout(2000)
            src = pg.evaluate("(document.querySelector('iframe[src*=\"in_iframe\"]') || document.querySelector('iframe') || {}).src || ''")
            if src:
                try:
                    return pg.evaluate("s => fetch(s, {credentials: 'include'}).then(r => r.text())", src)
                except Exception:  # noqa: S110 - fall back to the frame itself
                    pass
            for fr in pg.frames:
                if "in_iframe=1" in (fr.url or ""):
                    return fr.content()
            return pg.content()
        finally:
            b.close()


def icims_list(http, p, ctx):
    base = p["base"]
    cap = ctx.get("max_jobs_per_site", 1500)
    out, seen = [], set()
    ended = False
    browser = False
    for page in range(0, 200):
        url = f"{base}/jobs/search?ss=1&searchLocation=&in_iframe=1&pr={page}"
        try:
            html = http.get(url).text if not browser else render_icims(url.replace("&in_iframe=1", ""))
        except HttpError as e:
            if not out and not browser and re.search(r"HTTP (403|405|429)", str(e)):
                browser = True           # iCIMS often refuses plain requests; the same page loads in a real browser (slower)
                try:
                    html = render_icims(url.replace("&in_iframe=1", ""))
                except HttpError:
                    raise e
            elif not out:
                raise
            else:
                break
        new = 0
        for j in _icims_parse(html, base):
            if j["ext_id"] not in seen:
                seen.add(j["ext_id"])
                out.append(j)
                new += 1
        if not new:
            ended = bool(out)
            break
        if len(out) >= cap:
            break
    if not out:
        # an iCIMS site with no openings is legitimate; a different layout is not, so tell the two apart
        if re.search(r"no\s+(open\s+)?(jobs|positions|results)|0\s+jobs", html or "", re.I) and "icims" in (html or "").lower():
            return [], True
        seen = re.search(r"<title>(.*?)</title>", html or "", re.I | re.S)
        raise HttpError(f"iCIMS: no jobs could be read from the search page (got {len(html or '')} bytes, title '{(seen.group(1).strip() if seen else '')[:50]}', browser={browser})")
    return out, bool(ended and len(out) < cap)


# --------------------------------------------------------------------------- Adecco country sites ("adecco")
# adecco.com serves every country site from one search API; the site URL (/en-th/...) says which country to ask for.
ADECCO_LANGS = {   # ISO2 -> (country name, local-language codes used in the site's region filter)
    "th": ("Thailand", ["th"]), "au": ("Australia", ["en"]), "at": ("Austria", ["de"]), "be": ("Belgium", ["nl", "fr"]),
    "ca": ("Canada", ["en", "fr"]), "cz": ("Czechia", ["cs"]), "fi": ("Finland", ["fi"]), "fr": ("France", ["fr"]),
    "hk": ("Hong Kong", ["en", "zh"]), "id": ("Indonesia", ["id"]), "ie": ("Ireland", ["en"]), "it": ("Italy", ["it"]),
    "lu": ("Luxembourg", ["fr", "de"]), "my": ("Malaysia", ["en"]), "nl": ("Netherlands", ["nl"]), "nz": ("New Zealand", ["en"]),
    "no": ("Norway", ["no"]), "pe": ("Peru", ["es"]), "pl": ("Poland", ["pl"]), "pt": ("Portugal", ["pt"]),
    "pr": ("Puerto Rico", ["es"]), "ro": ("Romania", ["ro"]), "rs": ("Serbia", ["sr"]), "sg": ("Singapore", ["en"]),
    "kr": ("South Korea", ["ko"]), "es": ("Spain", ["es"]), "se": ("Sweden", ["sv"]), "ch": ("Switzerland", ["de", "fr", "it"]),
    "tw": ("Taiwan", ["zh"]), "us": ("United States", ["en"]), "uk": ("United Kingdom", ["en"]), "gb": ("United Kingdom", ["en"]), "de": ("Germany", ["de"]),
    "sa": ("Saudi Arabia", ["ar"]), "ae": ("United Arab Emirates", ["en", "ar"]), "jp": ("Japan", ["ja"]), "in": ("India", ["en"]),
    "vn": ("Vietnam", ["vi"]), "gr": ("Greece", ["el"]), "hu": ("Hungary", ["hu"]), "tr": ("Turkey", ["tr"]),
    "br": ("Brazil", ["pt"]), "cn": ("China", ["zh"]), "bg": ("Bulgaria", ["bg"]), "si": ("Slovenia", ["sl"]), "tn": ("Tunisia", ["fr"]),
}


def _adecco_regions():
    """Per-country request bodies captured from Adecco's own site by `discover` (adecco_regions.json)."""
    try:
        import json as _j
        from pathlib import Path as _P
        return _j.loads((_P(__file__).parent / "adecco_regions.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def adecco_list(http, p, ctx):
    m = re.search(r"/([a-z]{2}-([a-z]{2}))(?:/|$|\?)", p["url"].lower())
    if not m or m.group(2) not in ADECCO_LANGS:
        raise ValueError("Adecco URL needs a country path like https://www.adecco.com/en-th/jobs")
    locale, iso = m.group(1), m.group(2)
    country, langs = ADECCO_LANGS[iso]
    cap = ctx.get("max_jobs_per_site", 1500)
    known = _adecco_regions().get(locale)
    if known:      # replay the request the Adecco page itself makes for this country
        endpoint, base = known["endpoint"], known["body"]
        base_q = re.sub(r"&(?:rows|start)=\d+", "", base["queryString"])
    else:          # fallback guess from the country's language codes
        endpoint = "https://www.adecco.com/api/data/jobs/summarized"
        regions = " OR ".join(f"({lc}-{iso.upper() if iso != 'uk' else 'GB'})" for lc in ["en"] + [l for l in langs if l != "en"])
        base = {"filtersToDisplay": "", "siteName": "adecco", "brand": "adecco",
                "countryCode": iso if iso != "uk" else "gb", "languageCode": "en-US"}
        base_q = f"&fq=PublishedRegionCodeId:((en-US) OR {regions} )&sort=PostedDate desc"
    rows, out, seen, offset = 50, [], set(), 0
    while offset < cap:
        body = dict(base)
        body["queryString"] = f"{base_q}&rows={rows}&start={offset}"
        body["range"] = offset
        if "pageSize" in body:
            body["pageSize"] = rows
        r = http.post(endpoint, json=body, headers={"Accept": "application/json", "Referer": p["url"]})
        items = (r.json() or {}).get("jobs") or []
        new = 0
        for d in items:
            jid = d.get("jobId") or d.get("externalReference") or d.get("cisJobId")
            if not jid or jid in seen or not d.get("jobTitle"):
                continue
            seen.add(jid)
            new += 1
            city = d.get("jobLocation") or d.get("cityName") or ""
            loc = f"{city}, {country}" if city and country.lower() not in city.lower() else (city or country)
            desc = html_to_text(d.get("description") or d.get("clientJobDescription") or "")
            out.append(job(jid, d["jobTitle"], location=loc, description=desc, has_detail=len(desc) > 200,
                           url=d.get("applyUri") or p["url"], posted=str(d.get("postedDate") or "")[:10], remote=bool(d.get("isRemote")),
                           salary=""))
        if not new:
            break
        offset += len(items)
    return out, True


ADAPTERS = {
    "greenhouse": (gh_list, None),
    "lever": (lever_list, None),
    "ashby": (ashby_list, None),
    "workday": (wd_list, wd_detail),
    "smartrecruiters": (sr_list, sr_detail),
    "workable": (wk_list, wk_detail),
    "recruitee": (rc_list, None),
    "oracle_hcm": (oracle_list, oracle_detail),
    "eightfold": (ef_list, ef_detail),
    "sf_rmk": (rmk_list, generic_detail),
    "jsonapi": (jsonapi_list, None),
    "adecco": (adecco_list, None),
    "phenom": (phenom_list, generic_detail),
    "radancy": (radancy_list, generic_detail),
    "icims": (icims_list, generic_detail),
    "generic": (generic_list, generic_detail),
    "playwright": (playwright_list, generic_detail),
}
