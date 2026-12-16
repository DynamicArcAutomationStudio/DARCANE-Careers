"""The sites list: add a career site by URL, open the list in Excel, check it for problems,
and convert between the shared starter list (sites.csv) and your own sites.xlsx.

Why two formats: sites.xlsx is easy to edit in Excel. sites.csv is plain text, so on GitHub
every change to the shared list can be seen and reviewed line by line.
"""
import csv
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

from openpyxl import load_workbook

import paths
import xlsxio

CSV_HEADERS = ["Company", "URL", "Type", "Category", "Notes"]
XLSX_HEADERS = ["Enabled", "Company", "URL", "Type", "Notes", "Group", "Day"]
OFF = {"n", "no", "false", "0", "x", "off", "skip"}


class SitesLocked(Exception):
    """sites.xlsx is open in Excel, so it cannot be changed."""


def known_types():
    from adapters import ADAPTERS
    return {"auto", *(t.lower() for t in ADAPTERS)}


def normalize_url(url):
    url = str(url or "").strip()
    if url and not re.match(r"(POST\s+)?https?://", url, re.I):  # "POST https://host/api | {...}" is a jsonapi POST site
        url = "https://" + url
    return url


def web_address(url):
    """The plain web address of a site: 'POST https://host/api?page={page} | {"q": 1}' -> 'https://host/api?page={page}'."""
    return re.sub(r"^POST\s+", "", normalize_url(url), flags=re.I).split(" | ")[0].strip()


def url_key(url):
    p = urlparse(web_address(url).lower())
    return (re.sub(r"^www\.", "", p.netloc), p.path.rstrip("/"))


def sites_path(profile_path, prof=None):
    name = "sites.xlsx"
    if prof is not None:
        name = str(((prof.get("files") or {}).get("sites_file")) or name)
    p = Path(name)
    return p if p.is_absolute() else Path(profile_path).parent / p


# --------------------------------------------------------------------------- reading rows with their positions
def _header_index(ws):
    header = [str(c.value or "").strip().lower() for c in ws[1]] if ws.max_row else []
    idx = {}
    for i, h in enumerate(header):
        for k, names in xlsxio.SITE_HEADS.items():
            if h in names and k not in idx:
                idx[k] = i
    return idx


def _cell(row, i):
    v = row[i] if i < len(row) else None
    return "" if v is None else str(v).strip()


def rows(path):
    """Every site row in every tab, with sheet name and row number, including switched-off rows."""
    wb = load_workbook(path, read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        it = ws.iter_rows(values_only=True)
        header = next(it, None)
        if not header:
            continue
        idx = {}
        for i, h in enumerate(header):
            key = str(h or "").strip().lower()
            for k, names in xlsxio.SITE_HEADS.items():
                if key in names and k not in idx:
                    idx[k] = i
        if "url" not in idx:
            continue
        for n, row in enumerate(it, start=2):
            if not any(v not in (None, "") for v in row):
                continue
            cell = {k: _cell(row, i) for k, i in idx.items()}
            out.append({"sheet": ws.title, "row": n, "enabled": cell.get("enabled", "").lower() not in OFF,
                        "company": cell.get("company", ""), "url": cell.get("url", ""),
                        "type": cell.get("type") or "Auto", "notes": cell.get("notes", ""),
                        "group": cell.get("group", ""), "day": cell.get("day", "")})
    wb.close()
    return out


# --------------------------------------------------------------------------- check
def check(path):
    """-> (summary dict, list of problem strings). Problems never stop a run; they explain weak results."""
    problems, seen = [], {}
    types = known_types()
    data = rows(path)
    for r in data:
        where = f"{r['sheet']} row {r['row']}"
        if not r["url"]:
            problems.append(f"{where}: no URL ({r['company'] or 'unnamed'})")
            continue
        u = urlparse(web_address(r["url"]))
        if not u.netloc or "." not in u.netloc:
            problems.append(f"{where}: '{r['url']}' does not look like a web address")
        if r["type"].lower() not in types:
            problems.append(f"{where}: Type '{r['type']}' is not one of: {', '.join(sorted(types))}")
        bad_days = xlsxio.parse_days(r.get("day"))[1]
        if bad_days:
            problems.append(f"{where}: Day '{r['day']}' is not understood ({', '.join(bad_days)}), so the site is checked "
                            "every day. Use Daily, Mon ... Sun, Weekdays, or several days such as 'Mon, Thu'")
        key = url_key(r["url"])
        if key in seen:
            problems.append(f"{where}: same URL as {seen[key]}")
        else:
            seen[key] = where
    summary = {"rows": len(data), "enabled": sum(r["enabled"] for r in data),
               "tabs": sorted({r["sheet"] for r in data}),
               "groups": sorted({r["group"] for r in data if r.get("group")}, key=str.lower)}
    return summary, problems


# --------------------------------------------------------------------------- add a site
def guess_company(url):
    host = urlparse(web_address(url)).netloc.lower()
    path = [p for p in urlparse(web_address(url)).path.split("/") if p]
    shared = ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "smartrecruiters.com", "eightfold.ai")
    if any(host.endswith(s) for s in shared) and path:
        return path[0].replace("-", " ").title()
    host = re.sub(r"^(www|careers?|jobs|apply|boards?|job-boards)\.", "", host)
    return host.split(".")[0].replace("-", " ").title()


def detect(url):
    """Ask the adapters which platform a URL runs on. Needs internet. -> (type, message)."""
    from adapters import Http, detect as _detect
    try:
        ats, _ = _detect(Http(), normalize_url(url))
        return ats, f"Detected platform: {ats}"
    except Exception as e:
        return None, f"Could not check the site ({e.__class__.__name__}). It will be added and detected on the next run."


def add(path, company, url, type_="Auto", notes="", sheet=None):
    """Append one site. Raises ValueError for a duplicate, SitesLocked if Excel has the file open."""
    url = normalize_url(url)
    for r in rows(path):
        if r["url"] and url_key(r["url"]) == url_key(url):
            raise ValueError(f"already in the list: {r['company']} ({r['sheet']} row {r['row']})")
    wb = load_workbook(path)
    target = None
    for ws in wb.worksheets:
        if sheet and ws.title != sheet:
            continue
        idx = _header_index(ws)
        if "url" in idx:
            target = (ws, idx)
            break
    if target is None:
        raise ValueError("no tab with a URL column was found in the sites workbook")
    ws, idx = target
    row = ws.max_row + 1
    values = {"enabled": "Y", "company": company, "url": url, "type": type_, "notes": notes}
    for k, i in idx.items():
        ws.cell(row=row, column=i + 1, value=values.get(k, ""))
    _save(wb, path)
    return ws.title, row


def _save(wb, path):
    try:
        wb.save(path)
    except PermissionError as e:
        raise SitesLocked(str(path)) from e


# --------------------------------------------------------------------------- csv <-> xlsx
def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(fh)]


def _new_site_sheet(wb, title, index=None):
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    ws = wb.create_sheet(_tab_name(title), index)
    ws.append(XLSX_HEADERS)
    for c in range(1, len(XLSX_HEADERS) + 1):
        ws.cell(row=1, column=c).font = xlsxio.HEAD_FONT
        ws.cell(row=1, column=c).fill = xlsxio.HEAD_FILL
    for i, w in enumerate([9, 34, 70, 16, 44, 22, 14], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = "A1:G1"
    types = ["Auto"] + sorted(t for t in known_types() if t != "auto")
    dv = DataValidation(type="list", formula1='"' + ",".join(types) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add("D2:D5000")
    dv2 = DataValidation(type="list", formula1='"Y,N"', allow_blank=True)
    ws.add_data_validation(dv2)
    dv2.add("A2:A5000")
    dv3 = DataValidation(type="list", formula1='"Daily,Mon,Tue,Wed,Thu,Fri,Sat,Sun,Weekdays"', allow_blank=True,
                         showErrorMessage=False)  # pick one, or type several such as "Mon, Thu"
    ws.add_data_validation(dv3)
    dv3.add("G2:G5000")
    return ws


def build_xlsx(csv_path, xlsx_path):
    """Create a sites.xlsx from the shared starter list, one tab per Category, Instructions tab last.
    Each new group's Category is also its Group, so `darcane run --group "Healthcare & Pharma"` works at once."""
    xlsxio.write_sites_template(xlsx_path)  # gives the Instructions tab
    wb = load_workbook(xlsx_path)
    for ws in list(wb.worksheets):
        if "url" in _header_index(ws):
            wb.remove(ws)
    by_cat = {}
    for r in read_csv(csv_path):
        if r.get("URL"):
            by_cat.setdefault(r.get("Category") or "Sites", []).append(r)
    for i, (cat, items) in enumerate(by_cat.items()):
        ws = _new_site_sheet(wb, cat, index=i)
        for r in items:
            group = r.get("Group") or (cat if cat != "Sites" else "")
            ws.append(["Y", r.get("Company", ""), normalize_url(r["URL"]), r.get("Type") or "Auto", r.get("Notes", ""),
                       group, r.get("Day", "")])
    if not by_cat:
        _new_site_sheet(wb, "Sites", index=0)
    wb.active = 0
    _save(wb, xlsx_path)
    return sum(len(v) for v in by_cat.values())


def _tab_name(name):
    return re.sub(r"[\[\]:*?/\\]", "-", name)[:31] or "Sites"


def export_csv(xlsx_path, csv_path):
    """Write the sites workbook as CSV, e.g. to suggest additions to the shared list on GitHub."""
    data = [r for r in rows(xlsx_path) if r["url"]]
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_HEADERS)
        for r in sorted(data, key=lambda r: (r["sheet"].lower(), r["company"].lower())):
            w.writerow([r["company"], normalize_url(r["url"]), r["type"], r["sheet"], r["notes"]])
    return len(data)


def ensure(profile_path, prof, io=None):
    """Make sure a sites workbook exists, offering the shared starter list the first time."""
    path = sites_path(profile_path, prof)
    if path.exists():
        return path
    starter = paths.resource("starter", "sites.csv")
    n = len([r for r in read_csv(starter) if r.get("URL")]) if starter.exists() else 0
    if n and (io is None or io.yes(f"Start with the shared list of {n} company career sites? "
                                    "You can add and remove sites afterwards")):
        build_xlsx(starter, path)
    else:
        xlsxio.write_sites_template(path)
    return path


# --------------------------------------------------------------------------- open in Excel
def open_file(path):
    path = str(path)
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606 - opens the user's own file in their default app
    elif sys.platform == "darwin":
        subprocess.run(["open", path], check=False)
    else:
        subprocess.run(["xdg-open", path], check=False)


# --------------------------------------------------------------------------- the Setup screen for sites
def interactive(io, profile_path, prof):
    path = ensure(profile_path, prof, io)
    while True:
        summary, problems = check(path)
        io.say(f"\nSites list: {path}")
        io.say(f"  {summary['rows']} sites ({summary['enabled']} switched on) in {len(summary['tabs'])} tab(s)."
               + (f" {len(problems)} problem(s) found." if problems else ""))
        io.say("  1  Add a site by pasting its careers URL\n  2  Open the list in Excel to edit it"
               "\n  3  Show problems in the list\n  Enter  Back")
        choice = io.ask("Choice")
        if not choice:
            return
        if choice == "1":
            _add_interactive(io, path)
        elif choice == "2":
            io.say("Opening the list. Edit it, save it, close Excel, then come back here.")
            try:
                open_file(path)
            except OSError as e:
                io.say(f"Could not open it automatically ({e}). Open this file yourself: {path}")
            io.pause("Press Enter when you have saved and closed the file")
        elif choice == "3":
            if not problems:
                io.say("No problems found.")
            for p in problems[:50]:
                io.say(f"  - {p}")
            if len(problems) > 50:
                io.say(f"  ... and {len(problems) - 50} more")


def _add_interactive(io, path):
    url = io.ask("Paste the careers page URL (the page that lists the jobs)")
    if not url:
        return
    io.say("Checking the site...")
    found, message = detect(url)
    io.say(f"  {message}")
    if found == "generic":
        io.say("  No known job platform was found. DArcane Careers will read the page directly. If no jobs show up "
               "after a run, open the list and set Type to playwright for this site.")
    company = io.ask("Company name", guess_company(url))
    try:
        tab, row = add(path, company, url, "Auto")
        io.say(f"Added {company} ({tab} row {row}). Its jobs appear after the next run.")
    except SitesLocked:
        io.say("The sites list is open in Excel. Close it and try again.")
    except ValueError as e:
        io.say(f"Not added: {e}")
