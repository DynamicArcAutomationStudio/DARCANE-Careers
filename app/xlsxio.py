"""Excel in/out: read the sites workbook, write the tracker, and carry your tracking edits across runs."""
import os
import re
import shutil
from geo import place_info
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

STATUSES = ["New", "Interested", "Applied", "Phone Screen", "Interview", "Offer", "Rejected", "Withdrawn", "Not a fit"]
ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
HEAD_FILL = PatternFill("solid", fgColor="1F3864")
HEAD_FONT = Font(bold=True, color="FFFFFF")

# (header, db column, width)
JOB_COLS = [
    ("Score", "_score", 7), ("Status", "status", 14), ("Company", "company", 24), ("Title", "title", 48),
    ("Region", "_region", 22), ("Country", "_country", 16), ("City", "_city", 18), ("Remote", "_remote", 8),
    ("Flags", "_flags", 24), ("Link", "url", 34), ("Posted", "posted", 11), ("First Seen", "first_seen", 11),
    ("Applied Date", "applied_date", 12), ("Follow-up", "followup", 12), ("Contact", "contact", 18), ("Notes", "notes", 40),
    ("Job ID", "id", 20),
    ("Location (raw)", "location", 30), ("Why Scored", "score_detail", 40), ("AI Note", "llm_note", 40),   # hidden, kept for reference
]
HIDDEN_COLS = ("Location (raw)", "Why Scored", "AI Note")
APPLIED_STATUSES = ("Applied", "Phone Screen", "Interview", "Offer")
TRACK_HEADERS = {"Status": "status", "Applied Date": "applied_date", "Follow-up": "followup", "Contact": "contact", "Notes": "notes"}


def clean(v):
    return ILLEGAL.sub("", v) if isinstance(v, str) else v


def put(ws, r, c, v):
    cell = ws.cell(row=r, column=c, value=clean(v))
    if isinstance(v, str) and v.startswith("="):
        cell.data_type = "s"          # never let job text become a formula
    return cell


def as_date_text(v):
    if v is None or v == "":
        return ""
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    return str(v).strip()


# ------------------------------------------------------------------ sites workbook
SITE_HEADS = {
    "enabled": {"enabled", "active", "run", "include"},
    "company": {"company", "name", "employer", "organization", "organisation", "site"},
    "url": {"url", "link", "career url", "careers url", "career site", "website", "careers page", "career page"},
    "type": {"type", "ats", "platform", "adapter"},
    "notes": {"notes", "note", "comment", "tags", "category"},
    "group": {"group", "industry", "sector", "batch"},
    "day": {"day", "days", "run day", "run days", "schedule"},
}


def read_sites(path, include_disabled=False):
    """Every sheet with a URL column is read, so you can organise sites by tab/category. Blank URLs are skipped."""
    wb = load_workbook(path, read_only=True, data_only=True)
    out, seen = [], set()
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        header = next(rows, None)
        if not header:
            continue
        idx = {}
        for i, h in enumerate(header):
            key = str(h or "").strip().lower()
            for k, names in SITE_HEADS.items():
                if key in names and k not in idx:
                    idx[k] = i
        if "url" not in idx:
            continue
        for row in rows:
            def g(k):
                i = idx.get(k)
                return row[i] if i is not None and i < len(row) and row[i] is not None else ""
            url = str(g("url")).strip()
            if not url:
                continue
            if not re.match(r"(POST\s+)?https?://", url, re.I):
                url = "https://" + url
            en = str(g("enabled")).strip().lower()
            if en in ("n", "no", "false", "0", "x", "off", "skip") and not include_disabled:
                continue
            if url in seen:
                continue
            seen.add(url)
            company = str(g("company")).strip() or re.sub(r"^www\.", "", re.sub(r"https?://", "", url).split("/")[0])
            out.append({"url": url, "company": company, "type": str(g("type")).strip() or "Auto",
                        "notes": str(g("notes")).strip(), "sheet": ws.title,
                        "group": str(g("group")).strip(), "day": str(g("day")).strip()})
    wb.close()
    return out


_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def parse_days(text):
    """'Mon', 'Mon, Thu', 'Weekdays', 'Daily' or blank -> (set of weekday numbers 0=Mon..6=Sun, unknown words).
    Blank or Daily means every day, so a sites list without a Day column behaves exactly as before."""
    words = [w for w in re.split(r"[\s,;/&+]+", (text or "").strip().lower()) if w]
    if not words:
        return set(range(7)), []
    days, bad = set(), []
    for w in words:
        if w in ("daily", "every", "everyday", "day", "all", "and"):
            days |= set(range(7))
        elif w in ("weekday", "weekdays"):
            days |= set(range(5))
        elif w in ("weekend", "weekends"):
            days |= {5, 6}
        elif w[:3] in _DAYS and w[3:] in ("", "s", "day", "days", "sday", "nesday", "rsday", "urday", "ursday", "uesday", "nday"):
            days.add(_DAYS.index(w[:3]))
        else:
            bad.append(w)
    return (days or set(range(7))), bad


def day_matches(text, weekday):
    """True if a site with this Day text is polled on this weekday (0=Monday)."""
    return weekday in parse_days(text)[0]


def write_sites_template(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Sites"
    heads = ["Enabled", "Company", "URL", "Type", "Notes", "Group", "Day"]
    ws.append(heads)
    examples = [
        ("Y", "Example - Greenhouse company", "https://boards.greenhouse.io/examplecompany", "Auto", "delete these example rows", "Technology", "Daily"),
        ("Y", "Example - Lever company", "https://jobs.lever.co/examplecompany", "Auto", "", "Technology", "Daily"),
        ("Y", "Example - Workday company", "https://example.wd5.myworkdayjobs.com/en-US/External", "Auto", "", "Finance", "Mon"),
        ("Y", "Example - own careers page", "https://www.example.com/careers", "Auto", "tries JSON-LD, then job links", "Manufacturing", "Tue, Fri"),
        ("N", "Example - switched off", "https://jobs.ashbyhq.com/example", "Auto", "Enabled = N skips the row", "", ""),
    ]
    for r in examples:
        ws.append(r)
    for c in range(1, 8):
        ws.cell(row=1, column=c).font = HEAD_FONT
        ws.cell(row=1, column=c).fill = HEAD_FILL
    for i, w in enumerate([9, 34, 70, 16, 44, 22, 14], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    dv = DataValidation(type="list", formula1='"Auto,greenhouse,lever,ashby,workday,smartrecruiters,workable,recruitee,oracle_hcm,eightfold,sf_rmk,jsonapi,adecco,phenom,radancy,icims,generic,playwright"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add("D2:D2000")
    dv2 = DataValidation(type="list", formula1='"Y,N"', allow_blank=True)
    ws.add_data_validation(dv2)
    dv2.add("A2:A2000")
    dv3 = DataValidation(type="list", formula1='"Daily,Mon,Tue,Wed,Thu,Fri,Sat,Sun,Weekdays"', allow_blank=True, showErrorMessage=False)
    ws.add_data_validation(dv3)     # pick one, or type several: "Mon, Thu"
    dv3.add("G2:G2000")
    ins = wb.create_sheet("Instructions")
    for line in [
        "Paste one career-page URL per row. Only the URL is required.",
        "Company: optional label (defaults to the domain).",
        "Type: leave as Auto. The tool recognises Greenhouse, Lever, Ashby, Workday, Oracle Cloud HCM, Eightfold, SuccessFactors career sites, SmartRecruiters, Workable and Recruitee",
        "  from the URL or from the page's HTML. Use 'generic' for a plain careers page, 'playwright' for JavaScript-only pages.",
        "Enabled: N (or x) skips a row without deleting it.",
        "Group: any label you like (Finance, Manufacturing, Healthcare ...). Use it with:  python jobhunt.py run --group Finance",
        "Day: when to poll the site: Daily (or blank), Mon ... Sun, several days like 'Mon, Thu', or Weekdays. Used by:  python jobhunt.py run --today",
        "  A site with no Day is polled every day, so you can add Day later, group by group.",
        "You may add more tabs (e.g. one per category). Any tab with a 'URL' column is read; this Instructions tab is ignored.",
        "After editing, save and close the file, then run the tool. See the 'Sites' tab in jobs.xlsx for per-site health.",
    ]:
        ins.append([line])
    ins.column_dimensions["A"].width = 120
    wb.save(path)


# ------------------------------------------------------------------ tracker
def _display_score(r):
    s = r.get("score")
    if s is None:
        return None
    return round(0.5 * s + 0.5 * r["llm_score"], 1) if r.get("llm_score") is not None else s


def _style_header(ws, ncols):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=1, column=c)
        cell.font, cell.fill = HEAD_FONT, HEAD_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)


def import_tracking(path, store):
    """Copy Status / Applied / Follow-up / Contact / Notes you typed in jobs.xlsx back into the database."""
    path = Path(path)
    if not path.exists():
        return 0
    wb = load_workbook(path, read_only=True, data_only=True)
    if "Jobs" not in wb.sheetnames:
        wb.close()
        return 0
    rows = wb["Jobs"].iter_rows(values_only=True)
    header = [str(h or "").strip() for h in next(rows, [])]
    if "Job ID" not in header:
        wb.close()
        return 0
    jid_i = header.index("Job ID")
    cols = {h: header.index(h) for h in TRACK_HEADERS if h in header}
    n = 0
    for row in rows:
        if jid_i >= len(row) or not row[jid_i]:
            continue
        jid = str(row[jid_i])
        cur = store.tracking(jid)
        if cur is None:
            continue
        new = {}
        for h, i in cols.items():
            v = row[i] if i < len(row) else None
            v = as_date_text(v) if h in ("Applied Date", "Follow-up") else ("" if v is None else str(v).strip())
            if h == "Status" and not v:
                v = "New"
            new[TRACK_HEADERS[h]] = v
        diff = {k: v for k, v in new.items() if (cur.get(k) or "") != v}
        if diff:
            store.set_tracking(jid, diff)
            n += 1
    wb.close()
    store.db.commit()
    return n


def _backup(path, keep=14):
    path = Path(path)
    if not path.exists():
        return
    bdir = path.parent / "backups"
    bdir.mkdir(exist_ok=True)
    shutil.copy2(path, bdir / f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S}{path.suffix}")
    for old in sorted(bdir.glob(f"{path.stem}_*{path.suffix}"))[:-keep]:
        old.unlink(missing_ok=True)


def write_tracker(path, store, sites_cfg, min_score, stale_days=0):
    path = Path(path)
    today = date.today()
    # Applied Date is stamped once, the first time a job's Status shows you applied; an existing date is never changed.
    store.db.execute("UPDATE jobs SET applied_date=? WHERE status IN (%s) AND COALESCE(applied_date,'')=''" % ",".join("?" * len(APPLIED_STATUSES)),
                     (today.isoformat(),) + APPLIED_STATUSES)
    store.db.commit()
    rows = store.export_rows(min_score)
    if stale_days:
        cutoff = (today - timedelta(days=stale_days)).isoformat()
        rows = [r for r in rows if r["is_open"] or (r.get("status") not in ("New", "", None)) or (r.get("last_seen") or "") >= cutoff]
    rows.sort(key=lambda r: (-(_display_score(r) or 0), r.get("company") or ""))

    wb = Workbook()
    ws = wb.active
    ws.title = "Jobs"
    ws.append([h for h, _, _ in JOB_COLS])
    _style_header(ws, len(JOB_COLS))
    link_col = [h for h, _, _ in JOB_COLS].index("Link") + 1
    new_cut = (today - timedelta(days=2)).isoformat()
    for r in rows:
        flags = r.get("flags") or ""
        if (r.get("first_seen") or "") >= new_cut and r["status"] in ("New", "", None):
            flags = ("NEW; " + flags).strip("; ")
        if not r["is_open"]:
            flags = (flags + "; CLOSED (no longer listed)").strip("; ")
        pi = place_info(r.get("location"))
        r = dict(r, _score=_display_score(r), _flags=flags, _remote="Y" if r.get("remote") else "",
                 _region=pi["region"], _country=pi["country"], _city=pi["city"])
        ri = ws.max_row + 1
        for ci, (h, key, _) in enumerate(JOB_COLS, 1):
            v = r.get(key)
            if h in ("Applied Date", "Follow-up", "Posted", "First Seen") and v:
                try:
                    d = date.fromisoformat(str(v)[:10])
                    cell = ws.cell(row=ri, column=ci, value=d)
                    cell.number_format = "yyyy-mm-dd"
                    continue
                except ValueError:
                    pass
            cell = put(ws, ri, ci, v if v is not None else "")
            if h == "Status" and not v:
                cell.value = "New"
        url = r.get("url")
        if url:
            ws.cell(row=ri, column=link_col).hyperlink = url
            ws.cell(row=ri, column=link_col).font = Font(color="0563C1", underline="single")
    for ci, (h, _, w) in enumerate(JOB_COLS, 1):
        ws.column_dimensions[get_column_letter(ci)].width = w
        if h in HIDDEN_COLS:
            ws.column_dimensions[get_column_letter(ci)].hidden = True
    last = max(ws.max_row, 2)
    ws.freeze_panes = "E2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(JOB_COLS))}{last}"
    dv = DataValidation(type="list", formula1='"' + ",".join(STATUSES) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"B2:B{max(last, 2000)}")
    ws.conditional_formatting.add(f"A2:A{last}", ColorScaleRule(start_type="num", start_value=30, start_color="F8696B",
                                                                mid_type="num", mid_value=60, mid_color="FFEB84",
                                                                end_type="num", end_value=85, end_color="63BE7B"))
    for text, color in [("Applied", "BDD7EE"), ("Phone Screen", "C6E0B4"), ("Interview", "A9D08E"), ("Offer", "70AD47"),
                        ("Rejected", "D9D9D9"), ("Withdrawn", "D9D9D9"), ("Not a fit", "D9D9D9"), ("Interested", "FFE699")]:
        ws.conditional_formatting.add(f"B2:B{last}", CellIsRule(operator="equal", formula=[f'"{text}"'], fill=PatternFill("solid", bgColor=color)))

    # ---- Sites health sheet
    ss = wb.create_sheet("Sites")
    ss.append(["Company", "URL", "Type set", "Detected", "Last Polled", "Status", "Jobs Listed", "Fails in a row", "Last Error", "Tab"])
    _style_header(ss, 10)
    db_sites = store.site_rows()
    for s in sites_cfg:
        d = db_sites.get(s["url"], {})
        row = [s["company"], s["url"], s["type"], d.get("ats") or "", (d.get("last_polled") or "")[:16], d.get("last_status") or "not polled yet",
               d.get("last_count"), d.get("fail_count"), d.get("last_error") or "", s.get("sheet", "")]
        ri = ss.max_row + 1
        for ci, v in enumerate(row, 1):
            put(ss, ri, ci, v if v is not None else "")
        if d.get("last_status") == "FAILED":
            for ci in range(1, 11):
                ss.cell(row=ri, column=ci).fill = PatternFill("solid", fgColor="F8CBAD")
        elif d.get("ats") == "generic" and d.get("last_count") == 0:
            for ci in range(1, 11):
                ss.cell(row=ri, column=ci).fill = PatternFill("solid", fgColor="FFF2CC")
    for i, w in enumerate([28, 60, 11, 14, 17, 14, 11, 12, 60, 14], 1):
        ss.column_dimensions[get_column_letter(i)].width = w
    ss.freeze_panes = "A2"
    ss.auto_filter.ref = f"A1:J{max(ss.max_row, 2)}"

    # ---- Run log
    rl = wb.create_sheet("Run Log")
    rl.append(["Started", "Finished", "Sites polled", "Sites failed", "Jobs listed", "New jobs", "Closed", "AI-scored", "Note"])
    _style_header(rl, 9)
    for r in store.recent_runs():
        rl.append([r["started"], r["finished"], r["sites_polled"], r["sites_failed"], r["jobs_listed"], r["new_jobs"], r["closed"], r["llm_scored"], r["note"] or ""])
    for i, w in enumerate([20, 20, 12, 12, 12, 10, 8, 10, 50], 1):
        rl.column_dimensions[get_column_letter(i)].width = w

    # ---- save safely (never lose your edits)
    tmp = path.with_name(path.stem + ".tmp" + path.suffix)
    wb.save(tmp)
    try:
        _backup(path)
        os.replace(tmp, path)
        return path, len(rows)
    except PermissionError:
        alt = path.with_name(f"{path.stem}_latest{path.suffix}")       # one stable fallback file, overwritten each run
        try:
            os.replace(tmp, alt)
        except PermissionError:
            alt = path.with_name(f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S}{path.suffix}")
            os.replace(tmp, alt)
        return alt, len(rows)


# ------------------------------------------------------------------ site check report
def write_check_report(path, results):
    """results: list of (site, diagnosis dict). One row per site, worst problems first."""
    order = {"BLOCKED": 0, "RATE LIMITED": 1, "NOT FOUND": 2, "UNREACHABLE": 3, "ERROR": 4, "EMPTY": 5, "WEAK": 6, "PARTIAL": 7, "OK (browser)": 8, "OK": 9}
    colors = {"PARTIAL": "DDEBF7", "WEAK": "FCE4D6", "RATE LIMITED": "FFE699", "OK": "C6E0B4", "OK (browser)": "E2EFDA", "EMPTY": "FFF2CC", "BLOCKED": "F8CBAD", "NOT FOUND": "F4B084",
              "UNREACHABLE": "F4B084", "ERROR": "F4B084"}
    results = sorted(results, key=lambda r: (order.get(r[1]["result"], 9), r[0]["company"].lower()))
    wb = Workbook()
    ws = wb.active
    ws.title = "Site Check"
    heads = ["Result", "Company", "URL", "Detected", "Jobs Found", "What happened", "Suggested fix", "Set Type to",
             "Other platform seen", "Notes", "Tab"]
    ws.append(heads)
    _style_header(ws, len(heads))
    for s, d in results:
        ri = ws.max_row + 1
        row = [d["result"], s["company"], s["url"], d["ats"], d["listed"], d["what"], d["fix"], d["suggest_type"],
               d["unsupported"], " ".join(d["notes"]), s.get("sheet", "")]
        for ci, v in enumerate(row, 1):
            c = put(ws, ri, ci, v)
            c.alignment = Alignment(vertical="top", wrap_text=ci in (6, 7, 10))
        ws.cell(row=ri, column=1).fill = PatternFill("solid", fgColor=colors.get(d["result"], "FFFFFF"))
        ws.cell(row=ri, column=3).hyperlink = s["url"]
        ws.cell(row=ri, column=3).font = Font(color="0563C1", underline="single")
    for i, w in enumerate([14, 26, 50, 13, 10, 60, 60, 13, 22, 40, 12], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(heads))}{max(ws.max_row, 2)}"
    sm = wb.create_sheet("Summary")
    sm.append(["Result", "Sites"])
    _style_header(sm, 2)
    counts = {}
    for _, d in results:
        counts[d["result"]] = counts.get(d["result"], 0) + 1
    for k in sorted(counts, key=lambda k: order.get(k, 9)):
        sm.append([k, counts[k]])
    sm.append(["TOTAL", len(results)])
    sm.column_dimensions["A"].width = 18
    path = Path(path)
    tmp = path.with_name(path.stem + ".tmp" + path.suffix)
    wb.save(tmp)
    try:
        os.replace(tmp, path)
        return path
    except PermissionError:
        alt = path.with_name(f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S}{path.suffix}")
        os.replace(tmp, alt)
        return alt
