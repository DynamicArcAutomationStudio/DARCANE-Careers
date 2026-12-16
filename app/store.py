"""SQLite memory: jobs, sites, runs."""
import hashlib
import json
import sqlite3
from datetime import date, datetime, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
  id TEXT PRIMARY KEY, site_url TEXT, ats TEXT, company TEXT, title TEXT, location TEXT, remote INTEGER,
  url TEXT, department TEXT, posted TEXT, salary TEXT, description TEXT, has_detail INTEGER DEFAULT 0,
  detail_tries INTEGER DEFAULT 0, first_seen TEXT, last_seen TEXT, is_open INTEGER DEFAULT 1,
  score REAL, score_detail TEXT, flags TEXT, llm_score REAL, llm_note TEXT,
  status TEXT DEFAULT 'New', applied_date TEXT, followup TEXT, contact TEXT, notes TEXT);
CREATE INDEX IF NOT EXISTS ix_jobs_site ON jobs(site_url);
CREATE TABLE IF NOT EXISTS sites(
  url TEXT PRIMARY KEY, company TEXT, ats TEXT, params TEXT, last_polled TEXT, last_ok TEXT,
  last_status TEXT, last_count INTEGER, fail_count INTEGER DEFAULT 0, last_error TEXT);
CREATE TABLE IF NOT EXISTS skipped(id TEXT PRIMARY KEY, seen TEXT);
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, started TEXT, finished TEXT, sites_polled INTEGER, sites_failed INTEGER,
  jobs_listed INTEGER, new_jobs INTEGER, closed INTEGER, llm_scored INTEGER, note TEXT);
"""

TRACK_COLS = ["status", "applied_date", "followup", "contact", "notes"]


def job_id(ats, site_key, ext_id):
    return ats + ":" + hashlib.sha1(f"{site_key}|{ext_id}".encode()).hexdigest()[:16]


def now():
    return datetime.now().isoformat(timespec="seconds")


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(sites)")}
        if "added" not in cols:      # when the site first entered the list (for the quiet-site check)
            self.db.execute("ALTER TABLE sites ADD COLUMN added TEXT")
            self.db.execute("""UPDATE sites SET added=COALESCE((SELECT MIN(first_seen) FROM jobs WHERE jobs.site_url=sites.url), ?)""",
                            (date.today().isoformat(),))
        self.db.commit()

    def close(self):
        self.db.commit()
        self.db.close()

    # ---- sites -------------------------------------------------------------
    def sync_sites(self, sites):
        for s in sites:
            self.db.execute("INSERT INTO sites(url, company, added) VALUES(?,?,?) ON CONFLICT(url) DO UPDATE SET company=excluded.company",
                            (s["url"], s["company"], date.today().isoformat()))
        self.db.commit()

    def site_rows(self):
        return {r["url"]: dict(r) for r in self.db.execute("SELECT * FROM sites")}

    def last_new_job(self, min_score=0):
        """site url -> date its newest relevant job (score >= min_score, or not yet scored) was first seen"""
        q = "SELECT site_url, MAX(first_seen) AS d FROM jobs WHERE score IS NULL OR score>=? GROUP BY site_url"
        return {r["site_url"]: r["d"] for r in self.db.execute(q, (min_score,))}

    def save_detect(self, url, ats, params):
        self.db.execute("UPDATE sites SET ats=?, params=? WHERE url=?", (ats, json.dumps(params), url))

    def forget_detect(self, url):
        self.db.execute("UPDATE sites SET ats=NULL, params=NULL WHERE url=?", (url,))

    def site_result(self, url, ok, count, error=""):
        if ok:
            self.db.execute("UPDATE sites SET last_polled=?, last_ok=?, last_status='OK', last_count=?, fail_count=0, last_error=? WHERE url=?",
                            (now(), now(), count, error[:300], url))
        else:
            self.db.execute("UPDATE sites SET last_polled=?, last_status='FAILED', fail_count=COALESCE(fail_count,0)+1, last_error=? WHERE url=?",
                            (now(), error[:300], url))
        self.db.commit()

    # ---- jobs --------------------------------------------------------------
    def known(self):
        """-> (ids with full detail, ids still missing detail (retryable), recently skipped weak-title ids)"""
        full, partial = set(), set()
        for r in self.db.execute("SELECT id, has_detail, detail_tries FROM jobs"):
            (full if r["has_detail"] or r["detail_tries"] >= 3 else partial).add(r["id"])
        cutoff = (date.today() - timedelta(days=30)).isoformat()
        skipped = {r["id"] for r in self.db.execute("SELECT id FROM skipped WHERE seen>=?", (cutoff,))}
        return full, partial, skipped

    def add_skipped(self, ids):
        self.db.executemany("INSERT OR REPLACE INTO skipped(id, seen) VALUES(?,?)", [(i, date.today().isoformat()) for i in ids])

    def upsert_job(self, jid, site_url, ats, company, j, detail_failed=False):
        today = date.today().isoformat()
        row = self.db.execute("SELECT has_detail, description, detail_tries FROM jobs WHERE id=?", (jid,)).fetchone()
        remote = None if j.get("remote") is None else int(bool(j["remote"]))
        if row is None:
            self.db.execute(
                """INSERT INTO jobs(id, site_url, ats, company, title, location, remote, url, department, posted, salary,
                   description, has_detail, detail_tries, first_seen, last_seen, is_open)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                (jid, site_url, ats, company, j["title"], j["location"], remote, j["url"], j["department"], j["posted"],
                 j["salary"], j["description"], int(bool(j["has_detail"])), int(detail_failed), today, today))
            return True
        changed_desc = bool(j["description"]) and j["description"] != row["description"]
        self.db.execute(
            """UPDATE jobs SET last_seen=?, is_open=1, title=?, location=COALESCE(NULLIF(?,''),location), url=COALESCE(NULLIF(?,''),url),
               posted=COALESCE(NULLIF(?,''),posted), salary=COALESCE(NULLIF(?,''),salary), department=COALESCE(NULLIF(?,''),department),
               remote=COALESCE(?,remote), description=CASE WHEN ?<>'' THEN ? ELSE description END,
               has_detail=MAX(has_detail, ?), detail_tries=detail_tries+?, score=CASE WHEN ? THEN NULL ELSE score END
               WHERE id=?""",
            (today, j["title"], j["location"], j["url"], j["posted"], j["salary"], j["department"], remote,
             j["description"], j["description"], int(bool(j["has_detail"])), int(detail_failed), int(changed_desc), jid))
        return False

    def touch_seen(self, ids):
        today = date.today().isoformat()
        self.db.executemany("UPDATE jobs SET last_seen=?, is_open=1 WHERE id=?", [(today, i) for i in ids])

    def close_missing(self, site_url, seen_ids):
        cur = self.db.execute("SELECT id FROM jobs WHERE site_url=? AND is_open=1", (site_url,))
        gone = [r["id"] for r in cur if r["id"] not in seen_ids]
        self.db.executemany("UPDATE jobs SET is_open=0 WHERE id=?", [(i,) for i in gone])
        return len(gone)

    def close_orphans(self, site_urls):
        """Close open jobs whose site URL is no longer anywhere in sites.xlsx (the URL was changed or the row removed)."""
        keep = set(site_urls)
        cur = self.db.execute("SELECT DISTINCT site_url FROM jobs WHERE is_open=1")
        gone = [r["site_url"] for r in cur if r["site_url"] not in keep]
        n = 0
        for u in gone:
            n += self.db.execute("UPDATE jobs SET is_open=0 WHERE site_url=? AND is_open=1", (u,)).rowcount
        return n

    def unscored(self, everything=False):
        q = "SELECT * FROM jobs" + ("" if everything else " WHERE score IS NULL")
        return [dict(r) for r in self.db.execute(q)]

    def set_score(self, jid, score, detail, flags):
        self.db.execute("UPDATE jobs SET score=?, score_detail=?, flags=? WHERE id=?", (score, detail, flags, jid))

    def llm_candidates(self, min_score, limit):
        q = "SELECT * FROM jobs WHERE is_open=1 AND llm_score IS NULL AND score>=? ORDER BY score DESC LIMIT ?"
        return [dict(r) for r in self.db.execute(q, (min_score, limit))]

    def set_llm(self, jid, score, note):
        self.db.execute("UPDATE jobs SET llm_score=?, llm_note=? WHERE id=?", (score, note, jid))

    def export_rows(self, min_score):
        q = """SELECT * FROM jobs WHERE
               (is_open=1 AND COALESCE(score,0) >= ?)
               OR status NOT IN ('New','') OR COALESCE(notes,'')<>'' OR COALESCE(applied_date,'')<>''"""
        if min_score < 0:                      # dump mode: everything
            q = "SELECT * FROM jobs WHERE ? < 0"
        rows = [dict(r) for r in self.db.execute(q, (min_score,))]
        from adapters import clean_text
        for r in rows:
            r["title"] = clean_text(r.get("title"))
            r["location"] = clean_text(r.get("location"))
        # one row per company + title + location; rows the user has touched always stay
        touched = lambda r: (r.get("status") or "New") != "New" or r.get("notes") or r.get("applied_date")
        rows.sort(key=lambda r: (not touched(r), -(r.get("score") or 0)))
        seen, out = set(), []
        for r in rows:
            k = (r["company"], (r["title"] or "").lower(), (r["location"] or "").lower())
            if k in seen and not touched(r):
                continue
            seen.add(k)
            out.append(r)
        return out

    def set_tracking(self, jid, vals):
        sets = ", ".join(f"{k}=?" for k in vals)
        self.db.execute(f"UPDATE jobs SET {sets} WHERE id=?", (*vals.values(), jid))

    def tracking(self, jid):
        r = self.db.execute("SELECT status, applied_date, followup, contact, notes FROM jobs WHERE id=?", (jid,)).fetchone()
        return dict(r) if r else None

    # ---- runs --------------------------------------------------------------
    def log_run(self, **kw):
        cols = ", ".join(kw)
        self.db.execute(f"INSERT INTO runs({cols}) VALUES({','.join('?' * len(kw))})", tuple(kw.values()))
        self.db.commit()

    def recent_runs(self, n=30):
        return [dict(r) for r in self.db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (n,))]
