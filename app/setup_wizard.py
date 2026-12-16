"""DArcane Careers Setup: questions and answers that create or update your profile.yaml.

Run it as often as you like. Every question shows your current answer, and pressing
Enter keeps it, so you only change what you need to. Nothing is saved until you choose
Save, and the previous profile is backed up first.
"""
import re
import shutil
import sys
from datetime import datetime
from io import StringIO
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

import paths

LINE = "-" * 68
DISCLAIMER = """\
DArcane Careers is free software under the GNU GPL v3, provided WITHOUT ANY WARRANTY.
It reads public career pages. You are responsible for using it in line with
each site's terms, and for keeping the polite request delays switched on."""


def _yaml():
    y = YAML()
    y.preserve_quotes = True
    y.width = 110
    y.indent(mapping=2, sequence=4, offset=2)
    return y


# --------------------------------------------------------------------------- the questions
class Field:
    def __init__(self, key, kind, label, help_text, style="flow", minimum=None, countries=False):
        self.key = tuple(key.split("."))
        self.countries = countries  # names must be ones DArcane Careers recognises (see geo.py)
        self.kind = kind            # list | map | int | bool | output
        self.label = label
        self.help = help_text
        self.style = style          # how a list is written to the file: flow [a, b] or block (one per line)
        self.minimum = minimum


SECTIONS = [
    ("titles", "Job titles", [
        Field("target_titles", "list", "Job titles you want",
              "Full titles, e.g. Data Analyst or IT Operations Manager. Close matches score highest.", "block"),
        Field("title_keywords", "list", "Title words",
              "A title containing one of these words gets partial credit, e.g. supply chain, infrastructure."),
        Field("lower_priority_title_terms", "list", "Titles you want to see but rank lower",
              "A matching title stays in your tracker, loses points and is flagged Lower priority, e.g. technician."),
        Field("lower_priority_points", "int", "Points taken off lower-priority titles", "15 unless you change it.",
              minimum=0),
    ]),
    ("level", "Level and seniority", [
        Field("seniority_preferred", "list", "Levels you want", "Words such as analyst, senior, manager, lead, director."),
        Field("seniority_acceptable", "list", "Levels that are fine", "Acceptable but not ideal."),
        Field("seniority_stretch", "list", "Stretch levels", "Still shown, but scored a bit lower, e.g. vp."),
        Field("avoid_title_terms", "list", "Words that rule a title out",
              "Any title containing one of these is dropped, e.g. intern, sales, nurse."),
    ]),
    ("skills", "Skills and keywords", [
        Field("keywords_must", "list", "Key skills", "Looked for in the title and description. Count double."),
        Field("keywords_nice", "list", "Nice-to-have skills", "Count single."),
        Field("avoid_description_terms", "list", "Phrases that cost points",
              "Each one found in a description takes 10 points off, e.g. relocation required."),
    ]),
    ("location", "Location and remote work", [
        Field("accept_remote", "bool", "Do remote jobs count as a location match?", ""),
        Field("locations_ok", "list", "Places that suit you",
              "On-site jobs are fine if the location contains one of these, e.g. singapore, london, emea."),
        Field("restricted_regions", "list", "Regions you cannot work from",
              "Remote jobs limited to only these regions get a 'Region-restricted' flag, e.g. united states."),
        Field("countries_favored", "list", "Countries you would work in", "Jobs here score fully on location.",
              countries=True),
        Field("countries_excluded", "list", "Countries to leave out",
              "Jobs located only in these countries drop out of your tracker.", countries=True),
        Field("country_bonus", "map", "Bonus points by country",
              "Extra points for a country, typed as country=points, e.g. portugal=8.", countries=True),
        Field("remote_bonus", "int", "Bonus points for fully remote jobs", "0 turns it off.", minimum=0),
    ]),
    ("companies", "Pay", [
        Field("min_salary_usd", "int", "Minimum salary in USD (0 = ignore)",
              "Only applied when a posting states a USD figure.", minimum=0),
    ]),
    ("workday", "Search terms for Workday sites", [
        Field("workday_search_terms", "list", "Workday search terms",
              "Workday career sites hold thousands of jobs, so DArcane Careers searches them with these terms."),
    ]),
    ("output", "Where your tracker is saved", [
        Field("files.output_file", "output", "Tracker location",
              "Put it in a OneDrive, Google Drive or iCloud folder to see it on your phone."),
    ]),
]
PROFILE_SECTIONS = [s[0] for s in SECTIONS]
EXTRA_SECTIONS = [("sites", "Sites list (add a site, open in Excel, check)"),
                  ("schedule", "Daily automatic run"),
                  ("browser", "Browser engine for JavaScript-only sites")]


# --------------------------------------------------------------------------- input/output (swappable for tests)
class Console:
    def __init__(self, inp=input, out=print):
        self.inp, self.out = inp, out

    def say(self, text=""):
        self.out(text)

    def ask(self, prompt, default=None):
        suffix = f" [{default}]" if default not in (None, "") else ""
        ans = self.inp(f"{prompt}{suffix}: ").strip()
        return ans if ans else ("" if default is None else str(default))

    def yes(self, prompt, default=True):
        hint = "Y/n" if default else "y/N"
        while True:
            ans = self.inp(f"{prompt} [{hint}]: ").strip().lower()
            if not ans:
                return default
            if ans in ("y", "yes"):
                return True
            if ans in ("n", "no"):
                return False
            self.say("  Please type y or n.")

    def pause(self, prompt="Press Enter to continue"):
        self.inp(f"{prompt}... ")


# --------------------------------------------------------------------------- profile file helpers
def get(prof, key, default=None):
    node = prof
    for k in key:
        if not isinstance(node, dict) or k not in node:
            return default
        node = node[k]
    return node


def put(prof, key, value):
    node = prof
    for k in key[:-1]:
        if k not in node or not isinstance(node[k], dict):
            node[k] = CommentedMap()
        node = node[k]
    node[key[-1]] = value


def as_seq(items, style="block"):
    """Lists are written one item per line: easy to read and to edit by hand.
    An empty list stays as [] so the file still shows the key."""
    seq = CommentedSeq(items)
    if items:
        seq.fa.set_block_style()
    else:
        seq.fa.set_flow_style()
    return seq


def load(path):
    with open(path, encoding="utf-8") as fh:
        return _yaml().load(fh) or CommentedMap()


def dump(prof):
    buf = StringIO()
    _yaml().dump(prof, buf)
    return buf.getvalue()


def new_profile(preset_file=None):
    prof = load(paths.resource("profiles", "profile.template.yaml"))
    if preset_file:
        apply_preset(prof, preset_file)
    return prof


PRESET_SECTIONS = ("titles", "level", "skills", "workday")  # what "start again from a career type" replaces


def apply_preset(prof, preset_file, reset=False):
    """Copy a preset's starting answers into a profile. Settings the preset does not mention are kept,
    unless reset is True: then titles, levels, skills and search words go back to the template first."""
    if reset:
        template = load(paths.resource("profiles", "profile.template.yaml"))
        for name, _, fields in SECTIONS:
            if name in PRESET_SECTIONS:
                for f in fields:
                    put(prof, f.key, get(template, f.key))
        put(prof, ("it_audit_contributor",), get(template, ("it_audit_contributor",), False))
    preset = load(preset_file) or {}
    for k, v in (preset.get("values") or {}).items():
        field = next((f for _, _, fs in SECTIONS for f in fs if f.key == (k,)), None)
        style = field.style if field else "flow"
        put(prof, (k,), as_seq(list(v), style) if isinstance(v, list) else v)
    return prof


def presets():
    out = []
    for p in sorted(paths.resource("profiles", "presets").glob("*.yaml")):
        name = (load(p) or {}).get("name", p.stem)
        out.append((name, p))
    out.sort(key=lambda t: t[1].stem == "blank")  # "start from scratch" last
    return out


def preset_description(preset_file):
    return str((load(preset_file) or {}).get("description", "") or "")


def backup(path, keep=20):
    path = Path(path)
    if not path.exists():
        return None
    folder = path.parent / "backups"
    folder.mkdir(exist_ok=True)
    stamp = f"{path.stem}-{datetime.now():%Y%m%d-%H%M%S}"
    dest, n = folder / f"{stamp}{path.suffix}", 1
    while dest.exists():  # two backups in the same second: keep both
        n += 1
        dest = folder / f"{stamp}-{n}{path.suffix}"
    shutil.copy2(path, dest)
    for old in sorted(folder.glob(f"{path.stem}-*{path.suffix}"))[:-keep]:
        old.unlink()
    return dest


def save(prof, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(dump(prof), encoding="utf-8")
    tmp.replace(path)


# --------------------------------------------------------------------------- editors for each kind of answer
_LEAD = re.compile(r"^[^\w.]+|^\.+(?![A-Za-z])")


def clean_item(text):
    """One list entry as typed -> tidy text: spaces squeezed, stray leading marks removed.
    '  -  Pricing   Analyst ' -> 'Pricing Analyst'. '.NET', 'C++' and 'C#' are kept as they are."""
    text = " ".join(str(text or "").split())
    prev = None
    while text and text != prev:
        prev = text
        text = _LEAD.sub("", text).strip()
    return text


def _split(text):
    out = []
    for p in text.replace(";", ",").split(","):
        item = clean_item(p)
        if item:
            out.append(item)
    return out


def _numbers(spec, n):
    """Item numbers -> zero-based positions, ignoring anything out of range.
    '3, 5-7' -> {2, 4, 5, 6}. '2,-5', '2 5' and '2, -5' all mean items 2 and 5."""
    out = set()
    for part in re.split(r"[\s,;]+", spec or ""):
        part = part.lstrip("-")
        m = re.fullmatch(r"(\d+)-(\d+)", part)
        if m:
            a, b = sorted((int(m.group(1)), int(m.group(2))))
            out.update(range(a - 1, b))
        elif part.isdigit():
            out.add(int(part) - 1)
    return {i for i in out if 0 <= i < n}


def show_list(io, items, limit=15):
    if not items:
        io.say("  (empty)")
        return
    for i, item in enumerate(items[:limit], 1):
        io.say(f"  {i:>3}. {item}")
    if len(items) > limit:
        io.say(f"       ... and {len(items) - limit} more (type ? to see all)")


LIST_HELP = ("  To add: type items separated by commas, e.g. Data Analyst, Pricing Analyst\n"
             "  To remove: type - and the numbers. -2,5 removes items 2 and 5. -2-5 removes items 2 to 5.\n"
             "  'clear' empties the list. ? shows all of it.\n"
             "  Press Enter on an empty line to go to the next question.")


def edit_list(io, items):
    items = list(items or [])
    show_list(io, items)
    io.say(LIST_HELP)
    while True:
        ans = io.ask("  >")
        if not ans:
            return items
        low = ans.lower()
        if low == "?":
            show_list(io, items, limit=10_000)
        elif low == "??":
            show_countries(io)
        elif low == "clear":
            items = []
            io.say("  List cleared.")
        elif ans.startswith("-") and _numbers(ans[1:], len(items)):
            drop = _numbers(ans[1:], len(items))
            removed = [items[i] for i in sorted(drop)]
            items = [x for i, x in enumerate(items) if i not in drop]
            io.say(f"  Removed: {', '.join(removed)}")
            show_list(io, items)
        elif ans.startswith("-"):
            io.say("  Nothing removed. Use the numbers shown, e.g. -3 or -2-5.")
        else:
            have = {x.lower() for x in items}
            typed = _split(ans)
            added = [x for x in typed if x.lower() not in have]
            dupes = [x for x in typed if x.lower() in have]
            items += added
            if added:
                io.say(f"  Added: {', '.join(added)}")
            if dupes:
                io.say(f"  Already in the list: {', '.join(dupes)}")


def canonical_country(text):
    """'uk', 'turkey' or 'Deutschland' -> 'United Kingdom' / 'Türkiye' / 'Germany' (the names geo.py uses). None if unknown.
    Setup writes these standard names; the engine also accepts any case and the same aliases, and warns about the rest."""
    import geo
    return geo.canonical_country(" ".join(str(text or "").split())) or None


def country_names():
    import geo
    return sorted(geo.GEO)


def check_countries(io, names):
    """Keep only countries the engine recognises, in their exact spelling; explain the rest."""
    import difflib

    known, out = country_names(), []
    for n in names:
        c = canonical_country(n)
        if c:
            if c not in out:
                out.append(c)
            continue
        close = difflib.get_close_matches(str(n).title(), known, n=3, cutoff=0.6)
        hint = f" Did you mean: {', '.join(close)}?" if close else " Type ?? to see every country DArcane Careers knows."
        io.say(f"  '{n}' is not a country DArcane Careers recognises in job locations, so it was left out.{hint}")
    return out


def show_countries(io):
    names = country_names()
    io.say("  Countries DArcane Careers recognises:")
    for i in range(0, len(names), 6):
        io.say("    " + ", ".join(names[i:i + 6]))


def edit_map(io, mapping):
    pairs = [f"{k}={v}" for k, v in (mapping or {}).items()]
    show_list(io, pairs)
    io.say("  Type name=points to add or change, -name to remove, Enter on its own when done.")
    result = dict(mapping or {})
    while True:
        ans = io.ask("  >")
        if not ans:
            return result
        if ans.strip() == "??":
            show_countries(io)
            continue
        for part in [x.strip() for x in ans.replace(";", ",").split(",") if x.strip()]:
            if part.startswith("-"):
                gone = part[1:].strip().lower()
                result = {k: v for k, v in result.items() if k.lower() != gone}
            elif "=" in part:
                k, _, v = part.partition("=")
                try:
                    points = int(v.strip())
                    result = {old: pts for old, pts in result.items() if old.lower() != k.strip().lower()}
                    result[k.strip()] = points
                except ValueError:
                    io.say(f"  '{part}' skipped: points must be a whole number.")
            else:
                io.say(f"  '{part}' skipped: type it as name=points.")
        show_list(io, [f"{k}={v}" for k, v in result.items()])


def edit_int(io, label, current, minimum=None):
    while True:
        ans = io.ask(f"  {label}", current if current is not None else 0)
        try:
            val = int(float(ans))
        except ValueError:
            io.say("  Please type a whole number.")
            continue
        if minimum is not None and val < minimum:
            io.say(f"  Please type {minimum} or more.")
            continue
        return val


SYNC_HINTS = ("onedrive", "dropbox", "google drive", "googledrive", "icloud", "mobile documents")


def edit_output(io, current, data_dir):
    cur = Path(current or "jobs.xlsx")
    shown = cur if cur.is_absolute() else Path(data_dir) / cur
    io.say(f"  Now saved as: {shown}")
    ans = io.ask("  Folder to save jobs.xlsx in (Enter = keep)")
    if not ans:
        return current
    target = Path(ans.strip().strip('"')).expanduser()
    if target.suffix.lower() != ".xlsx":
        target = target / "jobs.xlsx"
    if not target.parent.exists():
        if not io.yes(f"  {target.parent} does not exist. Create it?"):
            return current
        target.parent.mkdir(parents=True, exist_ok=True)
    if target.parent.resolve() == Path(data_dir).resolve():
        return target.name
    return str(target)


def suggest_workday_terms(prof):
    terms, seen = [], set()
    for t in list(get(prof, ("title_keywords",), []) or []) + list(get(prof, ("target_titles",), []) or []):
        k = str(t).strip()
        if k and k.lower() not in seen:
            seen.add(k.lower())
            terms.append(k)
    return terms[:12]


def _same_country(typed, canonical):
    return canonical_country(typed) == canonical


# --------------------------------------------------------------------------- one section at a time
def run_section(io, prof, name, data_dir):
    title, fields = next((t, f) for n, t, f in SECTIONS if n == name)
    io.say(f"\n{LINE}\n{title}\n{LINE}")
    for f in fields:
        cur = get(prof, f.key)
        io.say(f"\n{f.label}")
        if f.help:
            io.say(f"  {f.help}")
        if f.kind == "list":
            if f.key == ("workday_search_terms",):
                suggestion = suggest_workday_terms(prof)
                if suggestion and [str(x) for x in (cur or [])] != suggestion:
                    io.say("  Suggested from your titles and title words:")
                    show_list(io, suggestion)
                    if io.yes("  Use the suggestion?", default=not cur):
                        cur = suggestion
            items = edit_list(io, [str(x) for x in (cur or [])])
            if f.countries:
                items = check_countries(io, items)
                missing = [c for c in ("Hong Kong SAR", "Macao SAR") if c not in items]
                if f.key == ("countries_excluded",) and "China" in items and missing:
                    io.say(f"  Note: {' and '.join(missing)} are separate from China. Add them too to leave them out.")
            put(prof, f.key, as_seq(items, f.style))
        elif f.kind == "map":
            mapping = edit_map(io, {str(k): v for k, v in (cur or {}).items()})
            if f.countries:
                keep = check_countries(io, list(mapping))
                mapping = {geo_name: mapping[k] for k in mapping for geo_name in keep if _same_country(k, geo_name)}
            put(prof, f.key, CommentedMap(mapping))
        elif f.kind == "int":
            put(prof, f.key, edit_int(io, "Value", cur, f.minimum))
        elif f.kind == "bool":
            put(prof, f.key, io.yes("  Answer", default=bool(cur) if cur is not None else True))
        elif f.kind == "output":
            put(prof, f.key, edit_output(io, cur, data_dir))
        if f.key == ("files", "output_file"):
            _warn_if_db_synced(io, data_dir)


def _warn_if_db_synced(io, data_dir):
    if any(h in str(data_dir).lower() for h in SYNC_HINTS):
        io.say("  Warning: your data folder is inside a synced folder. Syncing can damage the database "
               "(jobhunt.db). Move the data folder somewhere that is not synced.")


# --------------------------------------------------------------------------- summary of changes
def _flat(prof, fields=None):
    out = {}
    for f in fields or [f for _, _, fs in SECTIONS for f in fs]:
        v = get(prof, f.key)
        if isinstance(v, list):
            v = [str(x) for x in v]
        elif isinstance(v, dict):
            v = {str(k): v[k] for k in v}
        out[f.label] = v
    return out


def changes(before, after, fields=None):
    a, b = _flat(before, fields), _flat(after, fields)
    lines = []
    for label in b:
        old, new = a.get(label), b[label]
        if old == new:
            continue
        if isinstance(new, list):
            added = [x for x in new if x not in (old or [])]
            removed = [x for x in (old or []) if x not in new]
            bits = []
            if added:
                bits.append("+ " + ", ".join(added[:6]) + (" ..." if len(added) > 6 else ""))
            if removed:
                bits.append("- " + ", ".join(removed[:6]) + (" ..." if len(removed) > 6 else ""))
            lines.append(f"{label}: {' | '.join(bits) or 'reordered'}")
        else:
            lines.append(f"{label}: {old!r} -> {new!r}")
    return lines


# --------------------------------------------------------------------------- the whole flow
def choose_preset(io):
    options = presets()
    io.say("\nPick a starting point. You can change every answer afterwards.")
    for i, (name, _) in enumerate(options, 1):
        io.say(f"  {i}. {name}")
    while True:
        ans = io.ask("Number", 1)
        if ans.isdigit() and 1 <= int(ans) <= len(options):
            return options[int(ans) - 1][1]
        io.say("  Please type one of the numbers above.")


def menu(io):
    io.say(f"\n{LINE}\nWhat would you like to change?")
    for i, (_, title, _) in enumerate(SECTIONS, 1):
        io.say(f"  {i:>2}  {title}")
    base = len(SECTIONS)
    for j, (_, title) in enumerate(EXTRA_SECTIONS, base + 1):
        io.say(f"  {j:>2}  {title}")
    io.say("   A  Go through every question\n   S  Save and finish\n   Q  Quit without saving")
    return io.ask("Choice").strip().lower()


def run_extra(io, name, profile_path, prof):
    if name == "sites":
        import sitetool
        sitetool.interactive(io, profile_path, prof)
    elif name == "schedule":
        import scheduler
        scheduler.interactive(io, profile_path)
    elif name == "browser":
        import browser
        browser.interactive(io)


def main(profile_path=None, io=None):
    io = io or Console()
    profile_path = Path(profile_path or paths.default_profile())
    data_dir = profile_path.parent
    io.say(f"{LINE}\nDArcane Careers Setup\n{LINE}\n{DISCLAIMER}\n\nYour files are kept in: {data_dir}")

    first_run = not profile_path.exists()
    if first_run:
        io.say("\nWelcome! This looks like your first time, so we'll go through every question.")
        io.say("For each one, press Enter to keep what is shown, or type a change.")
        prof = new_profile(choose_preset(io))
        before = new_profile()
    else:
        prof = load(profile_path)
        before = load(profile_path)

    saved = False
    try:
        if first_run:
            for name in PROFILE_SECTIONS:
                run_section(io, prof, name, data_dir)
            _first_save(io, prof, profile_path)
            saved = True
            for name, _ in EXTRA_SECTIONS:
                run_extra(io, name, profile_path, prof)
            io.say("\nSetup is complete. Run DArcane Careers any time, or wait for the daily run.")
            io.say("You can come back to Setup whenever you want to change something.")
            return 0
        while True:
            choice = menu(io)
            if choice.isdigit() and 1 <= int(choice) <= len(SECTIONS):
                run_section(io, prof, SECTIONS[int(choice) - 1][0], data_dir)
            elif choice.isdigit() and len(SECTIONS) < int(choice) <= len(SECTIONS) + len(EXTRA_SECTIONS):
                run_extra(io, EXTRA_SECTIONS[int(choice) - len(SECTIONS) - 1][0], profile_path, prof)
            elif choice == "a":
                for name in PROFILE_SECTIONS:
                    run_section(io, prof, name, data_dir)
            elif choice == "s":
                return _finish(io, before, prof, profile_path)
            elif choice == "q":
                if not changes(before, prof) or io.yes("Quit and lose your unsaved changes?", default=False):
                    io.say("Nothing was saved.")
                    return 0
            else:
                io.say("Please type one of the choices shown.")
    except (KeyboardInterrupt, EOFError):
        io.say("\nStopped. Your profile is saved; run Setup again to finish the rest."
               if saved else "\nStopped. Nothing new was saved.")
        return 130


def _first_save(io, prof, profile_path):
    save(prof, profile_path)
    io.say(f"\nSaved your profile to {profile_path}")


def _finish(io, before, prof, profile_path):
    diff = changes(before, prof)
    if not diff:
        io.say("No changes to save.")
        return 0
    io.say(f"\n{LINE}\nYour changes:")
    for line in diff:
        io.say(f"  {line}")
    if not io.yes("Save these changes?"):
        io.say("Nothing was saved.")
        return 0
    b = backup(profile_path)
    save(prof, profile_path)
    io.say(f"Saved. The previous version is in {b}" if b else "Saved.")
    db = profile_path.parent / str(get(prof, ("files", "db_file"), "jobhunt.db"))
    if db.exists() and io.yes("Re-rank the jobs you already have with the new settings now? (close Excel first)"):
        rescore(profile_path, io)
    io.say("New matching jobs will appear after the next run.")
    return 0


def rescore(profile_path, io):
    import argparse

    import jobhunt
    try:
        jobhunt.cmd_rescore(argparse.Namespace(profile=str(profile_path), no_embed=False))
    except Exception as e:  # never lose the saved profile because of a rescore problem
        io.say(f"Re-ranking did not finish: {e}. Your settings are saved; run 'rescore' later.")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
