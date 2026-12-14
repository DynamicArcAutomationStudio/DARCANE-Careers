"""Local, free, deterministic scoring. No API calls."""
import re

from geo import countries as geo_countries

GENERIC_TOK = {"supervisor", "manager", "director", "head", "lead", "principal", "program", "project", "officer", "vp", "vice", "president",
               "specialist", "analyst", "consultant", "associate", "group", "global", "regional", "executive", "chief", "staff"}
STOP = {"the", "a", "an", "of", "and", "or", "for", "to", "in", "at", "ii", "iii", "i", "sr", "senior", "-", "&"}


def toks(s):
    return [t for t in re.findall(r"[a-z0-9+#]+", (s or "").lower()) if t not in STOP]


def term_re(term):
    """Whole-word match; a trailing * means prefix match (outsourc* -> outsourcing)."""
    t = term.lower().strip()
    stem = t.endswith("*")
    body = re.escape(t[:-1] if stem else t)
    return re.compile(r"(?<![a-z0-9])" + body + ("" if stem else r"(?![a-z0-9])"))


_ALIASES = {"uk": "United Kingdom", "gb": "United Kingdom", "great britain": "United Kingdom",
            "usa": "United States", "us": "United States", "u.s.": "United States",
            "america": "United States", "uae": "United Arab Emirates", "holland": "Netherlands",
            "czech republic": "Czechia", "korea": "South Korea"}


def _canon(name):
    """Match a country name from profile.yaml to geo.py's spelling (case-insensitive, common aliases)."""
    from geo import GEO
    n = str(name).strip()
    low = n.lower()
    for c in GEO:
        if c.lower() == low:
            return c
    if low in _ALIASES and _ALIASES[low] in GEO:
        return _ALIASES[low]
    print(f"WARNING: country '{n}' in profile.yaml is not recognised (check spelling)")
    return n


class Scorer:
    def __init__(self, prof, embedder=None):
        self.p = prof
        self.embedder = embedder
        self.targets = [(t, set(toks(t)), term_re(t)) for t in prof.get("target_titles", [])]
        self.tkw = [term_re(t) for t in prof.get("title_keywords", [])]
        self.avoid_title = [term_re(t) for t in prof.get("avoid_title_terms", [])]
        self.audit_re = re.compile(r"(?<![a-z0-9])(audit|audits|auditor|auditors)(?![a-z0-9])")
        self.it_audit_re = re.compile(r"(?<![a-z0-9])(it|i\.t\.|technology|information technology|cyber|cybersecurity|information security|infosec|systems|infrastructure|digital|data center|cloud)(?![a-z0-9])")
        self.lead_re = re.compile(r"(?<![a-z0-9])(manager|director|head|vp|avp|svp|evp|vice president|lead|principal|chief|supervisor|president|officer|executive)(?![a-z0-9])")
        self.it_audit_ic = bool(prof.get("it_audit_contributor", False))
        self.avoid_desc = [term_re(t) for t in prof.get("avoid_description_terms", [])]
        self.must = [(t, term_re(t)) for t in prof.get("keywords_must", [])]
        self.nice = [(t, term_re(t)) for t in prof.get("keywords_nice", [])]
        self.pref = [term_re(t) for t in prof.get("seniority_preferred", [])]
        self.acc = [term_re(t) for t in prof.get("seniority_acceptable", [])]
        self.stretch = [term_re(t) for t in prof.get("seniority_stretch", [])]
        self.fav_c = {_canon(c) for c in prof.get("countries_favored", []) or []}
        self.bonus_c = {_canon(k): v for k, v in (prof.get("country_bonus", {}) or {}).items()}
        self.exc_c = {_canon(c) for c in prof.get("countries_excluded", []) or []}
        self.loc_ok = [t.lower() for t in prof.get("locations_ok", [])]
        self.restricted = [t.lower() for t in prof.get("restricted_regions", [])]
        self.unrestricted = [t.lower() for t in prof.get("unrestricted_hints", [])]
        self.w = prof.get("weights", {})
        self.profile_vec = embedder.encode([prof.get("profile_text", "")])[0] if embedder else None

    # ---- title ---------------------------------------------------------
    def title_score(self, title):
        tl = (title or "").lower()
        if any(r.search(tl) for r in self.avoid_title):
            return 0.0
        if self.audit_re.search(tl):          # audit: only IT/cyber audit at individual-contributor level
            ok = self.it_audit_ic and self.it_audit_re.search(tl) and not self.lead_re.search(tl)
            return 0.8 if ok else 0.0
        tt = set(toks(title))
        best = 0.0
        for phrase, tset, phrase_re in self.targets:
            if not tset:
                continue
            if phrase_re.search(tl):
                return 1.0
            dom = (tset - GENERIC_TOK) or tset          # the distinctive words of the target
            gen = tset & GENERIC_TOK                    # manager / director / head ...
            need_gen = (gen - {"manager"}) or gen       # "Technology Project Manager" needs "project", not just "manager"
            ov = len(dom & tt)
            # need 2 distinctive words (or 1 if the target only has 1), plus the same level word (manager/director/...)
            if ov >= min(2, len(dom)) and (not need_gen or need_gen & tt):
                best = max(best, 0.9 * ov / len(dom))
        # broad topic words only count for management-level titles ("Infrastructure Manager", not "Infrastructure Engineer")
        kw = 0.55 if (any(r.search(tl) for r in self.tkw) and any(r.search(tl) for r in self.pref + self.stretch)) else 0.0
        return min(1.0, max(best, kw))

    def plausible(self, title):
        """Cheap gate deciding whether a full description is worth downloading."""
        return self.title_score(title) >= self.p.get("run", {}).get("detail_fetch_min_title_score", 0.3)

    # ---- pieces --------------------------------------------------------
    def keyword_score(self, text):
        hits, pts = [], 0
        for t, r in self.must:
            if r.search(text):
                hits.append(t)
                pts += 2
        for t, r in self.nice:
            if r.search(text):
                hits.append(t)
                pts += 1
        sat = float(self.p.get("keyword_saturation", 8)) or 8
        return min(1.0, pts / sat), hits

    def seniority_score(self, title):
        tl = (title or "").lower()
        if any(r.search(tl) for r in self.stretch):       # VP / managing director: still shown, a little lower
            return 0.7
        if any(r.search(tl) for r in self.pref):
            return 1.0
        if any(r.search(tl) for r in self.acc):
            return 0.6
        return 0.4

    def location_score(self, j):
        loc = re.sub(r"\[[a-z_]+\]", "", (j.get("location") or "").lower()).strip(" ,;")
        text = f"{loc} {(j.get('title') or '').lower()}"
        is_remote = bool(j.get("remote")) or bool(re.search(r"remote|work from home|anywhere|telecommut|distributed", text))
        flags = []
        cs = geo_countries(j.get("location") or "")
        if cs and not (cs & self.fav_c) and cs <= self.exc_c:      # every country named is on the exclusion list
            return 0.0, ["Excluded country"], False
        if cs & self.fav_c and not is_remote:
            return 1.0, flags, False
        if is_remote and self.p.get("accept_remote", True):
            restricted = any(r in loc for r in self.restricted)
            open_hint = any(u in loc for u in self.unrestricted)
            desc = (j.get("description") or "").lower()
            if (restricted and not open_hint) or re.search(r"must (reside|be located|live) in the (u\.?s|united states)", desc):
                flags.append("Region-restricted")
            # a restriction to a favored country (e.g. US-only remote) is still flagged for information but not penalised
            penal = "Region-restricted" in flags and not (cs & self.fav_c)
            return (0.6 if penal else 1.0), flags, True
        if any(t in loc for t in self.loc_ok):
            return 1.0, flags, False
        if not loc:
            return 0.4, ["Location unknown"], False
        return 0.0, ["Location mismatch"], False

    def salary_penalty(self, j):
        floor = self.p.get("min_salary_usd") or 0
        s = j.get("salary") or ""
        if not floor or not s or not re.search(r"\$|usd", s, re.I):
            return 0
        nums = []
        for m in re.finditer(r"(\d{2,3}(?:,\d{3})+|\d+(?:\.\d+)?\s?k|\d{5,6})", s, re.I):
            v = m.group(1).lower().replace(",", "").replace(" ", "")
            nums.append(float(v[:-1]) * 1000 if v.endswith("k") else float(v))
        nums = [n for n in nums if n >= 1000]
        return 10 if nums and max(nums) < floor else 0

    # ---- full score ----------------------------------------------------
    def score(self, j):
        title = j.get("title", "")
        text = f"{title} {j.get('description', '')}"
        flags, parts, detail = [], {}, []

        parts["title"] = self.title_score(title)
        parts["keywords"], hits = self.keyword_score(text)
        parts["seniority"] = self.seniority_score(title)
        parts["location"], lf, _remote = self.location_score(j)
        flags += lf
        excluded_country = "Excluded country" in lf
        if self.embedder and j.get("description"):
            import numpy as np
            v = self.embedder.encode([f"{title}. {j['description'][:1500]}"])[0]
            sim = float(np.dot(v, self.profile_vec) / (np.linalg.norm(v) * np.linalg.norm(self.profile_vec) + 1e-9))
            parts["semantic"] = max(0.0, min(1.0, (sim - 0.15) / 0.45))

        wsum = sum(self.w.get(k, 0) for k in parts) or 1
        raw = sum(parts[k] * self.w.get(k, 0) for k in parts) / wsum * 100

        if parts["title"] == 0.0 and (any(r.search(title.lower()) for r in self.avoid_title) or self.audit_re.search(title.lower())):
            raw = min(raw, 10)
            flags.append("Excluded title")
        for r in self.avoid_desc:
            if r.search((j.get("description") or "").lower()):
                raw -= 10
                flags.append("Avoid-term in description")
        if excluded_country:
            raw = min(raw, 20)
        else:
            cs = geo_countries(j.get("location") or "")
            b = max([self.bonus_c.get(c, 0) for c in cs] or [0])
            rb = self.p.get("remote_bonus", 0) if (_remote and "Region-restricted" not in lf) else 0
            if rb > b:
                raw += rb
                flags.append("Remote bonus")
            elif b:
                raw += b
                flags.append("Preferred country")
        sp = self.salary_penalty(j)
        if sp:
            raw -= sp
            flags.append("Below salary floor")
        if not j.get("has_detail") and not j.get("description"):
            flags.append("Title-only score")
        raw = max(0, min(100, raw))

        detail = " | ".join(f"{k} {v:.2f}" for k, v in parts.items())
        if hits:
            detail += " | hits: " + ", ".join(hits[:10])
        return round(raw, 1), detail, "; ".join(dict.fromkeys(flags))


def make_embedder(prof):
    if not prof.get("use_embeddings"):
        return None
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        print("  [warn] use_embeddings is true but sentence-transformers is not installed; continuing without it")
        return None
    return SentenceTransformer(prof.get("embedding_model", "all-MiniLM-L6-v2"))
