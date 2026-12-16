#!/usr/bin/env python3
"""jobhunt - poll career sites, score jobs locally, keep a tracker workbook.   Usage:  darcane run"""
import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
from pathlib import Path

import yaml

import adapters
import diagnose
import paths
import scoring
import xlsxio
from store import Store, job_id, now

__version__ = "0.3.1"
BASE = Path(__file__).resolve().parent
LOG_FH = None


def log(msg=""):
    print(msg, flush=True)
    if LOG_FH:
        LOG_FH.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
        LOG_FH.flush()


def load_profile(path):
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"No profile found at {path}. Run DArcane Careers Setup first:  darcane setup")
    prof = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    prof.setdefault("files", {})
    prof.setdefault("run", {})
    root = path.parent
    f = prof["files"]
    prof["_paths"] = {
        "sites": root / f.get("sites_file", "sites.xlsx"),
        "out": root / f.get("output_file", "jobs.xlsx"),
        "db": root / f.get("db_file", "jobhunt.db"),
        "root": root,
    }
    return prof


# ---------------------------------------------------------------- network side (runs in threads, never touches the DB)
def poll_site(site, cached, known, ctx, http, scorer, redetect):
    res = {"site": site, "ok": False, "ats": None, "params": None, "listed": 0, "keep": [], "seen": [], "dropped": 0,
           "skipped": [], "auth": False, "error": "", "forget": False, "found": 0}
    try:
        t = (site["type"] or "auto").lower()
        if cached and cached.get("ats") and cached.get("params") and not redetect and t in ("auto", cached["ats"]):
            ats, p = cached["ats"], json.loads(cached["params"])
        else:
            ats, p = adapters.detect(http, site["url"], site["type"])
        res["ats"], res["params"] = ats, p
        list_fn, detail_fn = adapters.ADAPTERS[ats]
        jobs, auth = list_fn(http, p, ctx)
        res["listed"], res["auth"] = len(jobs), auth
        res["found"] = getattr(jobs, "total_seen", len(jobs))
        pkey = json.dumps(p, sort_keys=True)
        full, _partial, skipped = known
        for j in jobs:
            jid = job_id(ats, pkey, j["ext_id"])
            j["id"] = jid
            res["seen"].append(jid)
            if jid in full or jid in skipped or not j["title"]:
                continue
            weak = j["weak_title"]
            if not weak and not scorer.plausible(j["title"]):
                res["dropped"] += 1
                continue
            failed = False
            if detail_fn and (weak or not j["has_detail"]):
                try:
                    detail_fn(http, p, j, ctx)
                except Exception:
                    failed = True
                    if weak:
                        continue          # a bare link label is not worth keeping
            if weak and not scorer.plausible(j["title"]):
                res["skipped"].append(jid)
                continue
            j["weak_title"] = False
            j["_detail_failed"] = failed
            res["keep"].append(j)
        res["ok"] = True
        if ats in ("generic", "playwright") and not jobs:
            res["error"] = "No jobs or job links found. Check the URL points at the job LIST, or set Type=playwright."
    except Exception as e:
        res["error"] = f"{type(e).__name__}: {str(e)[:250]}"
        res["forget"] = True
    return res


# ---------------------------------------------------------------- pipeline
def tracker_files(out):
    out = Path(out)
    alts = sorted(list(out.parent.glob(f"{out.stem}_2*{out.suffix}")) + list(out.parent.glob(f"{out.stem}_latest{out.suffix}")),
                  key=lambda p: p.stat().st_mtime)
    files = ([out] if out.exists() else [])
    files = sorted(files + alts, key=lambda p: p.stat().st_mtime)
    return files


def import_all_tracking(out, store):
    n = 0
    for f in tracker_files(out):
        try:
            n += xlsxio.import_tracking(f, store)
        except Exception as e:
            log(f"  [warn] could not read tracking from {f.name}: {e}")
    return n


def score_stage(store, scorer, everything=False):
    rows = store.unscored(everything)
    for r in rows:
        s, d, f = scorer.score(r)
        store.set_score(r["id"], s, d, f)
    store.db.commit()
    return len(rows)


def _keep_awake(on):
    """Windows only: stop the PC going to sleep while a run is in progress. Released when the run ends."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if on else 0x80000000)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
    except Exception:  # noqa: S110 - not being able to block sleep is harmless
        pass


def pick_sites(sites, group=None, today=False, day=None, weekday=None):
    """Apply --group and --today/--day to the site list. Returns (sites, message). Sites with no Day are polled every day."""
    note = []
    if group:
        want = group.strip().lower()
        names = sorted({s.get("group") for s in sites if s.get("group")})
        sites = [s for s in sites if (s.get("group") or "").strip().lower() == want]
        note.append(f"group '{group}': {len(sites)} site(s)" + ("" if sites else f"  (groups in sites.xlsx: {', '.join(names) or 'none yet'})"))
    if today or day:
        names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        if day:
            wd = xlsxio.parse_days(day)[0]
            if len(wd) != 1:
                raise SystemExit(f"--day needs one weekday such as Mon (got '{day}')")
            wd = next(iter(wd))
        else:
            wd = weekday if weekday is not None else datetime.now().weekday()
        for s in sites:
            bad = xlsxio.parse_days(s.get("day"))[1]
            if bad:
                log(f"  Day '{s.get('day')}' for {s['company']} not understood ({', '.join(bad)}); polled daily")
        before = len(sites)
        sites = [s for s in sites if xlsxio.day_matches(s.get("day"), wd)]
        note.append(f"{names[wd]}: {len(sites)} of {before} site(s) are scheduled for today")
    return sites, "; ".join(note)


def quiet_sites(sites, rows, last_new, today=None, quiet_days=90, every_days=7):
    """Sites that have given no relevant job for `quiet_days` are only polled every `every_days`.
    -> (sites to skip this run). A site that yields a job is back on its normal schedule at once (its newest job is then recent).
    Sites that are new, broken or listing nothing are never put on the slow schedule."""
    today = today or date.today()
    skip = []
    for s in sites:
        r = rows.get(s["url"]) or {}
        added = r.get("added")
        if not added or r.get("last_status") != "OK" or not (r.get("last_count") or 0):
            continue
        if (today - date.fromisoformat(added[:10])).days < quiet_days:
            continue
        newest = last_new.get(s["url"])
        if newest and (today - date.fromisoformat(newest[:10])).days < quiet_days:
            continue
        polled = r.get("last_polled")
        if polled and (today - date.fromisoformat(polled[:10])).days < every_days:
            skip.append(s)
    return skip


def cmd_run(args):
    _keep_awake(True)
    try:
        return _run(args)
    finally:
        _keep_awake(False)


def _run(args):
    prof = load_profile(args.profile)
    P = prof["_paths"]
    R = prof["run"]
    global LOG_FH
    (P["root"] / "logs").mkdir(exist_ok=True)
    LOG_FH = open(P["root"] / "logs" / "jobhunt.log", "a", encoding="utf-8")
    if not P["sites"].exists():
        log(f"No sites workbook found at {P['sites']}. Run:  darcane init")
        return 1
    started = now()
    store = Store(P["db"])
    import hashlib
    # every setting that affects scoring (all of profile.yaml except file names, run settings and the AI pass)
    rules = {k: v for k, v in prof.items() if k not in ("files", "run", "llm", "_paths", "profile_text")}
    rules_hash = hashlib.sha1(json.dumps(rules, sort_keys=True, default=str).encode(), usedforsecurity=False).hexdigest()
    hash_file = P["root"] / ".profile_hash"
    if not hash_file.exists() or hash_file.read_text().strip() != rules_hash:
        store.db.execute("DELETE FROM skipped")
        store.db.commit()
        args.rescore = True
        log("[0] profile.yaml matching rules changed since the last run: re-scoring everything and re-checking skipped pages")

    n = import_all_tracking(P["out"], store)
    log(f"[0] Imported tracking edits for {n} job(s) from the tracker workbook")

    sites = xlsxio.read_sites(P["sites"])
    orphans = store.close_orphans({s["url"] for s in xlsxio.read_sites(P["sites"], include_disabled=True)})
    if orphans:
        log(f"[1] closed {orphans} job(s) belonging to site URLs that are no longer in sites.xlsx (URL changed or row removed)")
    if args.only:
        sites = [s for s in sites if args.only.lower() in (s["company"] + s["url"]).lower()]
    sites, note = pick_sites(sites, group=getattr(args, "group", None), today=getattr(args, "today", False), day=getattr(args, "day", None))
    store.sync_sites(sites)
    rows = store.site_rows()
    quiet = []
    if not (args.only or getattr(args, "group", None) or getattr(args, "include_quiet", False)):
        quiet = quiet_sites(sites, rows, store.last_new_job(R.get("min_score_export", 35)),
                            quiet_days=R.get("quiet_after_days", 90), every_days=R.get("quiet_check_days", 7))
        if quiet:
            qurls = {s["url"] for s in quiet}
            sites = [s for s in sites if s["url"] not in qurls]
            try:
                (P["root"] / "logs" / "quiet_sites.txt").write_text(
                    f"{now()}  skipped today as quiet ({len(quiet)}):\n" + "\n".join(f"  {s['company']}" for s in sorted(quiet, key=lambda x: x['company'])) + "\n", encoding="utf-8")
            except OSError:
                pass
            log(f"[1] {len(quiet)} quiet site(s) skipped today (no relevant job for {R.get('quiet_after_days', 90)}+ days; checked every {R.get('quiet_check_days', 7)} days)")
    batch = 0 if args.all else (args.batch if args.batch is not None else R.get("batch_size", 0))
    order = sorted(sites, key=lambda s: rows.get(s["url"], {}).get("last_polled") or "")
    todo = order[:batch] if batch else order
    if note:
        log(f"[1] {note}")
    log(f"[1] Polling {len(todo)} of {len(sites)} sites (oldest-polled first)")

    embedder = None if args.no_embed else scoring.make_embedder(prof)
    scorer = scoring.Scorer(prof, embedder)
    http = adapters.Http(delay=R.get("per_host_delay_sec", 0.7))
    ctx = {"workday_search_terms": prof.get("workday_search_terms", []), "max_jobs_per_site": R.get("max_jobs_per_site", 1500),
           "generic_max_links": R.get("generic_max_links", 40), "plausible": scorer.plausible}
    known = store.known()

    stats = {"polled": 0, "failed": 0, "listed": 0, "new": 0, "closed": 0}

    def handle(res, tag):
        s = res["site"]
        if not res["ok"]:
            if res["forget"]:
                store.forget_detect(s["url"])
            store.site_result(s["url"], False, 0, res["error"])
            log(f"  [{tag}] FAIL {s['company'][:30]:30} {res['error'][:90]}")
            return False
        store.save_detect(s["url"], res["ats"], res["params"])
        new = 0
        for j in res["keep"]:
            new += store.upsert_job(j["id"], s["url"], res["ats"], s["company"], j, j.get("_detail_failed", False))
        store.touch_seen(res["seen"])
        store.add_skipped(res["skipped"])
        if res["auth"] and res["listed"] > 0:
            stats["closed"] += store.close_missing(s["url"], set(res["seen"]))
        store.site_result(s["url"], True, res["listed"], res["error"])
        stats["listed"] += res["listed"]
        stats["new"] += new
        extra = f"  ({res['found']} job links seen, none matched your titles)" if res["found"] and not res["listed"] else ""
        log(f"  [{tag}] ok   {s['company'][:30]:30} {res['ats']:15} listed={res['listed']:<5} kept={len(res['keep']):<3} new={new}{extra}")
        return True

    retry = []
    with ThreadPoolExecutor(max_workers=max(1, R.get("threads", 8))) as ex:
        futs = {ex.submit(poll_site, s, rows.get(s["url"]), known, ctx, http, scorer, args.redetect): s for s in todo}
        for i, fut in enumerate(as_completed(futs), 1):
            res = fut.result()
            stats["polled"] += 1
            if not handle(res, f"{i}/{len(todo)}"):
                if re.search(r"429|timed out|Timeout|ConnectionError", res["error"]) and "Page.goto" not in res["error"]:
                    retry.append(res["site"])
                else:
                    stats["failed"] += 1
            if i % 25 == 0:
                store.db.commit()
    store.db.commit()

    for rnd, (wait, wd_delay) in enumerate([(5, 5.0), (120, 8.0)], 1):     # slow second chances, one site at a time
        if not retry:
            break
        log(f"[1b] Retrying {len(retry)} rate-limited/timed-out site(s) slowly (round {rnd}"
            + (f", after a {wait}s pause" if rnd > 1 else "") + ")")
        time.sleep(wait)
        slow = adapters.Http(delay=3.0, workday_delay=wd_delay)
        still = []
        for n, s in enumerate(retry, 1):
            time.sleep(3)
            res = poll_site(s, store.site_rows().get(s["url"]), known, ctx, slow, scorer, False)
            ok = handle(res, f"retry {n}/{len(retry)}")
            if not ok and re.search(r"429|timed out|Timeout|ConnectionError", res["error"]) and "Page.goto" not in res["error"]:
                still.append(s)
            elif not ok:
                stats["failed"] += 1
        retry = still
    stats["failed"] += len(retry)
    store.db.commit()

    log("[2] Scoring")
    nscored = score_stage(store, scorer, everything=args.rescore)
    log(f"    scored {nscored} job(s)")

    llm_n = 0  # this package has no AI pass; the column is kept so the database matches the master format

    log("[4] Writing tracker workbook")
    store.log_run(started=started, finished=now(), sites_polled=stats["polled"], sites_failed=stats["failed"],
                  jobs_listed=stats["listed"], new_jobs=stats["new"], closed=stats["closed"], llm_scored=llm_n, note="")
    path, nrows = xlsxio.write_tracker(P["out"], store, xlsxio.read_sites(P["sites"]), R.get("min_score_export", 35), R.get("stale_after_days", 0))
    hash_file.write_text(rules_hash)
    log(f"\nDone. {stats['polled']} sites polled ({stats['failed']} failed), {stats['listed']} postings listed, "
        f"{stats['new']} new relevant jobs, {stats['closed']} closed.\n{nrows} jobs in {path}")
    if path != P["out"]:
        log(f"NOTE: {P['out'].name} was open in Excel, so results were saved to {path.name}. Close Excel before the next run.")
    store.close()
    LOG_FH.close()
    LOG_FH = None
    return 0


def cmd_rescore(args):
    """Re-score everything already stored (after editing profile.yaml) and rewrite the workbook. No network."""
    prof = load_profile(args.profile)
    P, R = prof["_paths"], prof["run"]
    store = Store(P["db"])
    import_all_tracking(P["out"], store)
    store.db.execute("DELETE FROM skipped")
    n = score_stage(store, scoring.Scorer(prof, None if args.no_embed else scoring.make_embedder(prof)), everything=True)
    path, rows = xlsxio.write_tracker(P["out"], store, xlsxio.read_sites(P["sites"]) if P["sites"].exists() else [],
                                      R.get("min_score_export", 35), R.get("stale_after_days", 0))
    print(f"Re-scored {n} jobs; {rows} rows written to {path}")
    store.close()
    return 0


def _check_ctx(prof, scorer):
    return {"workday_search_terms": [""], "max_jobs_per_site": 20, "generic_max_links": 5, "plausible": scorer.plausible}


def cmd_check(args):
    """Dry run over every site: no jobs are stored. Writes site_check.xlsx explaining every failure."""
    prof = load_profile(args.profile)
    P, R = prof["_paths"], prof["run"]
    if not P["sites"].exists():
        print(f"No sites workbook at {P['sites']}. Run:  darcane init")
        return 1
    sites = xlsxio.read_sites(P["sites"])
    if args.only:
        sites = [s for s in sites if args.only.lower() in (s["company"] + s["url"]).lower()]
    http = adapters.Http(delay=R.get("per_host_delay_sec", 0.7))
    ctx = _check_ctx(prof, scoring.Scorer(prof))
    print(f"Checking {len(sites)} site(s){' (with browser fallback)' if args.browser else ''} ...")
    results = []
    with ThreadPoolExecutor(max_workers=max(1, R.get("threads", 8))) as ex:
        futs = {ex.submit(diagnose.diagnose, http, s, ctx, args.browser): s for s in sites}
        for i, fut in enumerate(as_completed(futs), 1):
            s = futs[fut]
            try:
                d = fut.result()
            except Exception as e:
                d = {"result": "ERROR", "ats": "", "listed": 0, "what": f"{type(e).__name__}: {str(e)[:160]}", "fix": "Report it in a GitHub issue.",
                     "suggest_type": "", "suggest_url": "", "unsupported": "", "notes": []}
            results.append((s, d))
            print(f"  [{i}/{len(sites)}] {d['result']:12} {s['company'][:32]:32} {d['ats'] or '-':14} {d['listed']:>4}  {d['what'][:70]}")
    again = [i for i, (_, d) in enumerate(results) if d["result"] in ("RATE LIMITED", "UNREACHABLE")]
    if again:
        print(f"\nRetrying {len(again)} rate-limited/timed-out site(s) one at a time, slowly ...")
        slow = adapters.Http(delay=3.0)
        for n, i in enumerate(again, 1):
            s = results[i][0]
            time.sleep(4)
            try:
                d = diagnose.diagnose(slow, s, ctx, args.browser)
            except Exception:
                continue
            results[i] = (s, d)
            print(f"  [{n}/{len(again)}] {d['result']:12} {s['company'][:32]:32} {d['ats'] or '-':14} {d['listed']:>4}")
    path = xlsxio.write_check_report(P["root"] / "site_check.xlsx", results)
    counts = {}
    for _, d in results:
        counts[d["result"]] = counts.get(d["result"], 0) + 1
    print("\nSummary: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print(f"Full report with fixes: {path}")
    return 0


def cmd_discover(args):
    """Open careers pages in a browser and record which platform / JSON endpoint each one uses (for building adapters)."""
    import discover
    prof = load_profile(args.profile)
    P = prof["_paths"]
    sites = xlsxio.read_sites(P["sites"])
    store = Store(P["db"])
    rows = store.site_rows()
    store.close()
    if args.only:
        sites = [s for s in sites if args.only.lower() in (s["company"] + s["url"]).lower()]
    elif not args.all:       # default: the sites that currently return nothing through the generic reader
        sites = [s for s in sites if (rows.get(s["url"], {}).get("ats") in ("generic", "playwright", None))
                 and not (rows.get(s["url"], {}).get("last_count") or 0)]
    if args.limit:
        sites = sites[:args.limit]
    print(f"Discovering the platform behind {len(sites)} site(s) with a headless browser (about 20 seconds each) ...")
    out_json, out_xlsx = P["root"] / "discovery.json", P["root"] / "discovery.xlsx"
    res = discover.run_discovery(sites, out_json, out_xlsx, print)
    plats = {}
    for r in res:
        for p in r["platforms"]:
            plats[p] = plats.get(p, 0) + 1
    print("\nPlatforms seen: " + ", ".join(f"{k}={v}" for k, v in sorted(plats.items(), key=lambda x: -x[1])))
    print(f"Sites with a JSON job list found: {sum(1 for r in res if r['api'])}; blocked: {sum(1 for r in res if r['status']=='blocked')}")
    print(f"Done. Send me {out_json.name}  (readable copy: {out_xlsx.name})")
    return 0


def cmd_dump(args):
    """Write EVERY job in the database (any score, excluded countries, closed) to jobs_all.xlsx - the normal tracker hides low scorers."""
    prof = load_profile(args.profile)
    P = prof["_paths"]
    store = Store(P["db"])
    out = P["root"] / "jobs_all.xlsx"
    path, rows = xlsxio.write_tracker(out, store, xlsxio.read_sites(P["sites"]) if P["sites"].exists() else [], -1, 0)
    store.close()
    print(f"{rows} jobs written to {path} (this is a read-only view; edits in it are not imported)")
    return 0


def cmd_diagnose(args):
    prof = load_profile(args.profile)
    scorer = scoring.Scorer(prof)
    http = adapters.Http(delay=0.3)
    site = {"url": args.url if args.url.startswith("http") else "https://" + args.url, "company": args.url, "type": args.type}
    d = diagnose.diagnose(http, site, _check_ctx(prof, scorer), args.browser)
    print(f"URL:        {site['url']}\nResult:     {d['result']}\nDetected:   {d['ats'] or '-'}\nJobs found: {d['listed']}")
    print(f"Why:        {d['what']}\nFix:        {d['fix']}")
    if d["suggest_type"]:
        print(f"Set Type to: {d['suggest_type']}")
    if d["unsupported"]:
        print(f"Other platform(s) seen: {d['unsupported']}")
    for n in d["notes"]:
        print(f"Note:       {n}")
    return 0


def cmd_init(args):
    prof = load_profile(args.profile)
    P = prof["_paths"]
    if P["sites"].exists():
        print(f"{P['sites'].name} already exists - left untouched.")
    else:
        xlsxio.write_sites_template(P["sites"])
        print(f"Created {P['sites']}. Paste your career-page URLs into the 'Sites' tab, then run:  darcane run")
    return 0


def cmd_setup(args):
    """The windowed Setup when this computer can show one; the text version otherwise or with --text."""
    if not getattr(args, "text", False):
        try:
            import setup_gui
            if setup_gui.can_open():
                args.windowed = True
                return setup_gui.main(args.profile)
        except ImportError:  # Python without Tk (on Linux: sudo apt install python3-tk)
            pass
    import setup_wizard
    return setup_wizard.main(args.profile)


def cmd_sites(args):
    import sitetool
    prof = load_profile(args.profile)
    path = sitetool.sites_path(args.profile, prof)
    if args.action == "add":
        if not args.url:
            raise SystemExit("Usage: darcane sites add <careers URL> [--company NAME]")
        _found, message = sitetool.detect(args.url)
        print(message)
        company = args.company or sitetool.guess_company(args.url)
        try:
            tab, row = sitetool.add(path, company, args.url, "Auto")
        except sitetool.SitesLocked:
            raise SystemExit("The sites list is open in Excel. Close it and try again.") from None
        except ValueError as e:
            raise SystemExit(f"Not added: {e}") from None
        print(f"Added {company} ({tab} row {row}).")
    elif args.action == "check":
        summary, problems = sitetool.check(path)
        print(f"{summary['rows']} sites ({summary['enabled']} switched on) in {len(summary['tabs'])} tab(s).")
        for p in problems:
            print(f"  - {p}")
        return 1 if problems else 0
    elif args.action == "open":
        sitetool.open_file(path)
    elif args.action == "export":
        out = Path(args.url or path.with_suffix(".csv"))
        n = sitetool.export_csv(path, out)
        print(f"Wrote {n} sites to {out}")
    return 0


def cmd_schedule(args):
    import scheduler
    if args.action == "off":
        scheduler.remove()
        print("Daily run switched off.")
    elif args.action == "on":
        h, m = scheduler.parse_time(args.time or "07:30")
        scheduler.install(Path(args.profile), h, m)
        print(f"DArcane Careers will run every day at {h:02d}:{m:02d}.")
    else:
        print(f"Daily run: {scheduler.status() or 'off'}")
    return 0


def cmd_browser(args):
    import browser
    return browser.install()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    paths.use_shared_browsers()
    ap = argparse.ArgumentParser(prog="darcane", description="Find jobs on company career sites and rank them for you.")
    ap.add_argument("--profile", default=str(paths.default_profile()), help="path to profile.yaml (default: %(default)s)")
    ap.add_argument("--version", action="version", version=f"DArcane Careers {__version__}")
    ap.add_argument("--pause", action="store_true", help="wait for Enter before closing (used by shortcuts)")
    sub = ap.add_subparsers(dest="cmd")
    su = sub.add_parser("setup", help="create or change your preferences (the default when no command is given)")
    su.add_argument("--text", action="store_true", help="answer the questions in this window instead of opening the Setup window")
    sub.add_parser("init", help="create the sites.xlsx template")
    r = sub.add_parser("run", help="poll -> score -> export (the daily command)")
    r.add_argument("--batch", type=int, help="poll only this many sites (oldest-polled first)")
    r.add_argument("--all", action="store_true", help="ignore batch_size, poll every site")
    r.add_argument("--only", help="only sites whose company/URL contains this text")
    r.add_argument("--group", help="only sites in this Group (the Group column of sites.xlsx), e.g. Finance")
    r.add_argument("--today", action="store_true", help="only sites whose Day column includes today (blank or Daily = every day)")
    r.add_argument("--day", help="like --today for another weekday, e.g. --day Mon (for testing)")
    r.add_argument("--include-quiet", action="store_true", help="also poll quiet sites (no relevant job for 90+ days), which are normally checked weekly")
    r.add_argument("--redetect", action="store_true", help="re-detect the ATS type of each site")
    r.add_argument("--rescore", action="store_true", help="re-score all stored jobs")
    r.add_argument("--no-embed", action="store_true")
    c = sub.add_parser("check", help="test EVERY site without storing anything; writes site_check.xlsx with fixes")
    c.add_argument("--only")
    c.add_argument("--browser", action="store_true", help="for failures, also test with a real browser (needs playwright)")
    dg = sub.add_parser("diagnose", help="explain why one URL does or does not work")
    dg.add_argument("url")
    dg.add_argument("--type", default="auto")
    dg.add_argument("--browser", action="store_true")
    d = sub.add_parser("discover", help="find which platform/endpoint each zero-result careers page uses (browser, ~20s per site)")
    d.add_argument("--only")
    d.add_argument("--all", action="store_true", help="every site, not just the ones returning nothing")
    d.add_argument("--limit", type=int)
    sub.add_parser("dump", help="write every job in the database to jobs_all.xlsx, including low scores and excluded countries")
    s = sub.add_parser("rescore", help="re-score stored jobs after editing profile.yaml (no network)")
    s.add_argument("--no-embed", action="store_true")
    st = sub.add_parser("sites", help="add, check, open or export the sites list")
    st.add_argument("action", choices=["add", "check", "open", "export"])
    st.add_argument("url", nargs="?", help="careers URL for add; output file for export")
    st.add_argument("--company")
    sc = sub.add_parser("schedule", help="switch the daily automatic run on or off")
    sc.add_argument("action", choices=["on", "off", "status"], nargs="?", default="status")
    sc.add_argument("time", nargs="?", help="time of day for 'on', e.g. 07:30")
    sub.add_parser("browser-install", help="download the browser engine for JavaScript-only sites")
    args = ap.parse_args(["setup"] if paths.setup_app() else None)  # DarcaneCareersSetup.exe only ever opens Setup
    cmds = {"init": cmd_init, "run": cmd_run, "rescore": cmd_rescore, "check": cmd_check, "diagnose": cmd_diagnose,
            "discover": cmd_discover, "dump": cmd_dump, "setup": cmd_setup, "sites": cmd_sites,
            "schedule": cmd_schedule, "browser-install": cmd_browser}
    pause = (args.pause or (args.cmd is None and paths.frozen())) and not paths.setup_app()  # a shortcut or a double-click
    try:
        return cmds[args.cmd or "setup"](args)
    except KeyboardInterrupt:
        print("Interrupted - progress so far is saved in the database; run again to continue.")
        return 130
    except SystemExit as e:
        if pause and isinstance(e.code, str):  # a friendly message such as "run setup first": show it, then wait
            print(e.code)
            return 1
        raise
    finally:
        if pause and not getattr(args, "windowed", False):  # the Setup window has its own Close button
            try:
                input("\nPress Enter to close...")
            except EOFError:
                pass


if __name__ == "__main__":
    sys.exit(main())
