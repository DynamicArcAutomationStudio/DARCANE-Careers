"""DArcane Careers Setup in a window (Windows, Mac and Linux, using Tk, which comes with Python).

The same settings as the text Setup in setup_wizard.py, one step per screen:
  - "Step N of M" at the top of every screen, Back and Next at the bottom,
    and the list of steps on the left to jump straight to one
  - one box per job title, skill or word, with tick boxes to remove them
  - regions on the left and their countries on the right, with "tick every country"
Nothing is written until you click Save. The previous profile is backed up first.
Start the text version instead with:  darcane setup --text
"""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
import traceback
import unicodedata
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import paths
import setup_wizard as sw

RED = "#A4161A"       # step headings
BLUE = "#1A4FA0"      # instructions
GREY = "#5F6368"      # notes
BOX_BG = "#EEF3FB"    # explanation boxes
PURPLE = "#430148"    # the logo's purple
SEL_BG = "#F6E3E3"    # the current step in the step list

EXTRA_FIELDS = [sw.Field("unrestricted_hints", "list", "Words that mean work from anywhere", "")]
DIFF_FIELDS = [f for _, _, fs in sw.SECTIONS for f in fs] + EXTRA_FIELDS
GUIDE_URL = "https://github.com/DynamicArcAutomationStudio/DArcane-Careers/blob/main/docs/user-guide.md"
FIELD = {".".join(f.key): f for f in DIFF_FIELDS}

GUI_HELP = {
    "lower_priority_title_terms": "Matching titles stay in your tracker but lose points and are flagged Lower priority.",
    "keywords_must": "For example: excel, sql.",
    "keywords_nice": "For example: tableau, sap.",
    "avoid_description_terms": "For example: relocation required.",
    "restricted_regions": "",
    "locations_ok": "",
    "workday_search_terms": "Workday and Oracle career sites hold thousands of jobs, so DArcane Careers searches them "
                            "with these words.",
}

LIST_HELP = [
    "Each box holds one item.",
    "To add: click Add, type in the new box, then press Enter to get another box.",
    "To remove: tick the box beside each item you don't want, then click Remove ticked.",
    "When this page looks right, click Next.",
]


# --------------------------------------------------------------------------- helpers without any window
def can_open():
    """True if this computer can show the Setup window."""
    if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    try:
        r = tk.Tk()
        r.withdraw()
        r.destroy()
        return True
    except tk.TclError:
        return False


def _sort_key(name):
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()


def country_groups():
    """{region: [countries]} for every country DArcane Careers recognises in job locations, from geo.py."""
    import geo
    groups = {r: list(cs) for r, cs in geo.region_countries().items()}
    placed = {c for cs in groups.values() for c in cs}
    rest = [c for c in geo.GEO if c not in placed]
    if rest:
        groups["Other"] = rest
    return {r: sorted(cs, key=_sort_key) for r, cs in groups.items() if cs}


def known_countries(values):
    """-> (countries in DArcane Careers' own spelling, names it does not recognise)."""
    good, bad = [], []
    for v in values or []:
        c = sw.canonical_country(str(v))
        if c:
            if c not in good:
                good.append(c)
        elif str(v).strip():
            bad.append(str(v))
    return good, bad


def clean_list(values):
    """Tidy each entry and drop blanks and repeats (case does not matter)."""
    out, seen = [], set()
    for v in values:
        item = sw.clean_item(v)
        if item and item.lower() not in seen:
            seen.add(item.lower())
            out.append(item)
    return out


def autowrap(label, margin=4):
    """Make a label wrap its text at whatever width it is given (it must be stretched by grid or pack)."""
    label.bind("<Configure>", lambda e: label.configure(wraplength=max(80, e.width - margin)))
    return label


def _log_without_console(data_dir):
    """The windowed Windows app has no console: keep anything printed in logs/setup.log for bug reports."""
    if sys.stdout is not None:
        return None
    log = Path(data_dir) / "logs" / "setup.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    fh = open(log, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - stays open while Setup runs
    sys.stdout = sys.stderr = fh
    return log


# --------------------------------------------------------------------------- building blocks
class ScrollFrame(ttk.Frame):
    """A frame with a vertical scroll bar. Put widgets in .inner."""

    def __init__(self, parent, height=200):
        super().__init__(parent)
        bg = ttk.Style().lookup("TFrame", "background") or "#F0F0F0"
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, height=height, background=bg)
        bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.scroll_owner = self
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas.scroll_owner = self

    def scroll(self, steps):
        if self.canvas.yview() != (0.0, 1.0):
            self.canvas.yview_scroll(steps, "units")

    def show(self, widget):
        """Scroll so that widget (inside .inner) is visible."""
        self.update_idletasks()
        top, height = widget.winfo_y(), max(1, self.inner.winfo_height())
        view = self.canvas.winfo_height()
        first, last = self.canvas.yview()
        if top < first * height or top + widget.winfo_height() > last * height:
            self.canvas.yview_moveto(max(0.0, (top - view / 2) / height))


class ItemList(ttk.Frame):
    """One entry box per item, each with a tick box; Add and Remove ticked buttons below."""

    def __init__(self, parent, label, help_lines, items, height=150, add_text="Add", examples=""):
        super().__init__(parent)
        self.label = label
        ttk.Label(self, text=label, style="Bold.TLabel").grid(row=0, column=0, sticky="w")
        r = 1
        for line in help_lines:
            autowrap(ttk.Label(self, text=line, style="Note.TLabel", justify="left")).grid(row=r, column=0, sticky="ew")
            r += 1
        self.box = ScrollFrame(self, height=height)
        self.box.grid(row=r, column=0, sticky="nsew", pady=(4, 4))
        self.rowconfigure(r, weight=1)
        self.columnconfigure(0, weight=1)
        bar = ttk.Frame(self)
        bar.grid(row=r + 1, column=0, sticky="w")
        self.add_btn = ttk.Button(bar, text=add_text, command=lambda: self.add_row(focus=True))
        self.add_btn.grid(row=0, column=0)
        self.remove_btn = ttk.Button(bar, text="Remove ticked", command=self.remove_ticked, state="disabled")
        self.remove_btn.grid(row=0, column=1, padx=(6, 0))
        self.count = ttk.Label(bar, style="Note.TLabel")
        self.count.grid(row=0, column=2, padx=(10, 0))
        self.count_below = False
        self.bind("<Configure>", self._fit_count, add="+")
        self.empty = autowrap(ttk.Label(self.box.inner, text="Nothing here yet. Click " + add_text + " to add one."
                                        + (f" For example: {examples}" if examples else ""), style="Note.TLabel"))
        self.rows = []
        for it in items:
            self.add_row(str(it))
        self._regrid()

    def add_row(self, text="", focus=False, at=None):
        fr = ttk.Frame(self.box.inner)
        row = {"frame": fr, "tick": tk.BooleanVar(value=False), "text": tk.StringVar(value=text)}
        row["text"].trace_add("write", lambda *_: self._update())
        ttk.Checkbutton(fr, variable=row["tick"], command=self._update).pack(side="left")
        row["entry"] = ttk.Entry(fr, textvariable=row["text"])
        row["entry"].pack(side="left", fill="x", expand=True, padx=(2, 6), pady=1)
        row["entry"].bind("<Return>", lambda e, rw=row: self._enter(rw))
        row["entry"].bind("<KP_Enter>", lambda e, rw=row: self._enter(rw))
        self.rows.insert(len(self.rows) if at is None else at, row)
        self._regrid()
        if focus:
            row["entry"].focus_set()
            self.box.show(fr)
        return row

    def _enter(self, row):
        i = self.rows.index(row)
        if i + 1 < len(self.rows):
            nxt = self.rows[i + 1]["entry"]
            nxt.focus_set()
            nxt.icursor("end")
            self.box.show(nxt)
        elif row["text"].get().strip():
            self.add_row(focus=True)
        return "break"

    def remove_ticked(self):
        keep = []
        for row in self.rows:
            if row["tick"].get():
                row["frame"].destroy()
            else:
                keep.append(row)
        self.rows = keep
        self._regrid()

    def tick_all(self, value=True):
        for row in self.rows:
            row["tick"].set(value)
        self._update()

    def _regrid(self):
        for i, row in enumerate(self.rows):
            row["frame"].grid(row=i, column=0, sticky="ew")
        self.box.inner.columnconfigure(0, weight=1)
        if self.rows:
            self.empty.grid_remove()
        else:
            self.empty.grid(row=0, column=0, sticky="ew", padx=4, pady=4)
        self._update()

    def _update(self):
        self.remove_btn.configure(state="normal" if any(r["tick"].get() for r in self.rows) else "disabled")
        n = len([r for r in self.rows if r["text"].get().strip()])
        self.count.configure(text=f"{n} item{'s' if n != 1 else ''}")
        self._fit_count()

    def add_button(self, text, command):
        """An extra button after the count, e.g. "Fill in from my job titles"."""
        bar = self.add_btn.master
        ttk.Button(bar, text=text, command=command).grid(row=0, column=len(bar.grid_slaves(row=0)) + 1, padx=(6, 0))
        self._fit_count()

    def _fit_count(self, _event=None):
        """In a narrow column the count goes under the buttons, so it is never cut off."""
        buttons = [w for w in self.add_btn.master.winfo_children() if w is not self.count]
        need = sum(b.winfo_reqwidth() + 6 for b in buttons) + self.count.winfo_reqwidth() + 10
        below = 1 < self.winfo_width() < need
        if below != self.count_below:
            self.count_below = below
            if below:
                self.count.grid_configure(row=1, column=0, columnspan=2, padx=0, sticky="w")
            else:
                self.count.grid_configure(row=0, column=2, columnspan=1, padx=(10, 0), sticky="")

    def values(self):
        return clean_list(r["text"].get() for r in self.rows)


class PointsList(ttk.Frame):
    """Rows of country + points, for country_bonus."""

    def __init__(self, parent, label, help_lines, mapping, countries, height=150):
        super().__init__(parent)
        self.countries = countries
        ttk.Label(self, text=label, style="Bold.TLabel").grid(row=0, column=0, sticky="w")
        r = 1
        for line in help_lines:
            autowrap(ttk.Label(self, text=line, style="Note.TLabel", justify="left")).grid(row=r, column=0, sticky="ew")
            r += 1
        self.box = ScrollFrame(self, height=height)
        self.box.grid(row=r, column=0, sticky="nsew", pady=(4, 4))
        self.rowconfigure(r, weight=1)
        self.columnconfigure(0, weight=1)
        bar = ttk.Frame(self)
        bar.grid(row=r + 1, column=0, sticky="w")
        ttk.Button(bar, text="Add a country", command=lambda: self.add_row(focus=True)).pack(side="left")
        self.remove_btn = ttk.Button(bar, text="Remove ticked", command=self.remove_ticked, state="disabled")
        self.remove_btn.pack(side="left", padx=(6, 0))
        self.empty = autowrap(ttk.Label(self.box.inner, text="No extra points set. Click Add a country to add some.",
                                        style="Note.TLabel"))
        self.rows = []
        for c, pts in (mapping or {}).items():
            self.add_row(c, pts)
        self._regrid()

    def add_row(self, country="", points=5, focus=False):
        fr = ttk.Frame(self.box.inner)
        row = {"frame": fr, "tick": tk.BooleanVar(value=False), "country": tk.StringVar(value=country),
               "points": tk.StringVar(value=str(points))}
        ttk.Checkbutton(fr, variable=row["tick"], command=self._update).pack(side="left")
        combo = ttk.Combobox(fr, textvariable=row["country"], values=self.countries, state="readonly", width=24)
        combo.pack(side="left", padx=(2, 6), pady=1)
        ttk.Label(fr, text="+").pack(side="left")
        ttk.Spinbox(fr, from_=0, to=50, textvariable=row["points"], width=5).pack(side="left", padx=(2, 4))
        ttk.Label(fr, text="points", style="Note.TLabel").pack(side="left")
        self.rows.append(row)
        self._regrid()
        if focus:
            combo.focus_set()
            self.box.show(fr)

    def remove_ticked(self):
        keep = []
        for row in self.rows:
            if row["tick"].get():
                row["frame"].destroy()
            else:
                keep.append(row)
        self.rows = keep
        self._regrid()

    def _regrid(self):
        for i, row in enumerate(self.rows):
            row["frame"].grid(row=i, column=0, sticky="w")
        if self.rows:
            self.empty.grid_remove()
        else:
            self.empty.grid(row=0, column=0, sticky="ew", padx=4, pady=4)
        self.box.inner.columnconfigure(0, weight=1)
        self._update()

    def _update(self):
        self.remove_btn.configure(state="normal" if any(r["tick"].get() for r in self.rows) else "disabled")

    def values(self):
        out = {}
        for row in self.rows:
            c = row["country"].get().strip()
            try:
                pts = int(float(row["points"].get() or 0))
            except ValueError:
                pts = 0
            if c and pts > 0:
                out[c] = pts
        return out


class CountryPicker(ttk.Frame):
    """Regions on the left, the chosen region's countries on the right, a summary underneath."""

    def __init__(self, parent, groups, selected, locked=None, height=240):
        super().__init__(parent)
        self.groups = groups
        self.locked = locked or {}  # country -> why it cannot be ticked here
        self.vars = {c: tk.BooleanVar(value=c in selected and c not in self.locked) for cs in groups.values() for c in cs}
        app = parent.winfo_toplevel().app

        top = ttk.Frame(self)
        top.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        ttk.Button(top, text="Tick every country", command=lambda: self._set_all(True)).pack(side="left")
        ttk.Button(top, text="Untick every country", command=lambda: self._set_all(False)).pack(side="left", padx=6)

        left = ttk.Frame(self)
        left.grid(row=1, column=0, sticky="nsw", padx=(0, 12))
        ttk.Label(left, text="Regions", style="Bold.TLabel").pack(anchor="w")
        self.regions = list(groups)
        self.listbox = tk.Listbox(left, exportselection=False, activestyle="none", height=len(self.regions),
                                  width=26, font=app.font, selectbackground=BLUE, selectforeground="white")
        self.listbox.pack(anchor="nw", fill="y", expand=True)
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._show(self._region()))

        right = ttk.Frame(self)
        right.grid(row=1, column=1, sticky="nsew")
        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)
        head = ttk.Frame(right)
        head.pack(fill="x")
        self.region_label = ttk.Label(head, style="Bold.TLabel")
        self.region_label.pack(side="left")
        ttk.Button(head, text="Untick this region", command=lambda: self._set_region(False)).pack(side="right")
        ttk.Button(head, text="Tick this region", command=lambda: self._set_region(True)).pack(side="right", padx=6)
        self.box = ScrollFrame(right, height=height)
        self.box.pack(fill="both", expand=True, pady=(4, 0))
        self.summary = autowrap(ttk.Label(self, style="Note.TLabel", justify="left"))
        self.summary.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        first = next((i for i, r in enumerate(self.regions) if any(self.vars[c].get() for c in groups[r])), 0)
        self._refresh()
        self.listbox.selection_set(first)
        self._show(self.regions[first])

    def _region(self):
        sel = self.listbox.curselection()
        return self.regions[sel[0]] if sel else self.regions[0]

    def _show(self, region):
        for w in self.box.inner.winfo_children():
            w.destroy()
        self.region_label.configure(text=f"Countries in {region}")
        cols = 3
        for i, c in enumerate(self.groups[region]):
            note = self.locked.get(c)
            cb = ttk.Checkbutton(self.box.inner, text=c + (f"  ({note})" if note else ""), variable=self.vars[c],
                                 command=self._refresh)
            if note:
                cb.state(["disabled"])
            cb.grid(row=i // cols, column=i % cols, sticky="w", padx=(4, 16), pady=1)
        self.box.canvas.yview_moveto(0)

    def _set_all(self, value):
        for c, v in self.vars.items():
            v.set(value and c not in self.locked)
        self._refresh()

    def _set_region(self, value):
        for c in self.groups[self._region()]:
            self.vars[c].set(value and c not in self.locked)
        self._refresh()

    def _refresh(self):
        sel = self.listbox.curselection()
        self.listbox.delete(0, "end")
        for r in self.regions:
            n = sum(self.vars[c].get() for c in self.groups[r])
            self.listbox.insert("end", f"{r}  ({n} of {len(self.groups[r])})")
        if sel:
            self.listbox.selection_set(sel[0])
        chosen = self.values()
        if not chosen:
            self.summary.configure(text="No countries ticked.")
        else:
            shown = ", ".join(chosen[:12]) + (f" and {len(chosen) - 12} more" if len(chosen) > 12 else "")
            self.summary.configure(text=f"{len(chosen)} countr{'y' if len(chosen) == 1 else 'ies'} ticked: {shown}")

    def values(self):
        return sorted((c for c, v in self.vars.items() if v.get() and c not in self.locked), key=_sort_key)


class CommandWindow(tk.Toplevel):
    """Runs one DArcane Careers command (such as rescore) and shows what it prints."""

    def __init__(self, app, title, args, done=None):
        super().__init__(app.root)
        self.title(title)
        self.transient(app.root)
        self.geometry(f"{app.px(680)}x{app.px(380)}")
        self.done, self.lines, self.code = done, queue.Queue(), None
        ttk.Label(self, text=title, style="Head.TLabel").pack(anchor="w", padx=12, pady=(10, 4))
        self.status = ttk.Label(self, text="Working... this window updates as it goes.", style="Help.TLabel")
        self.status.pack(anchor="w", padx=12)
        self.text = tk.Text(self, height=12, wrap="word", font=app.font)
        self.text.pack(fill="both", expand=True, padx=12, pady=8)
        self.close_btn = ttk.Button(self, text="Close", command=self._close, state="disabled")
        self.close_btn.pack(anchor="e", padx=12, pady=(0, 10))
        self.protocol("WM_DELETE_WINDOW", self._close)
        threading.Thread(target=self._run, args=(paths.self_command(*args),), daemon=True).start()
        self.after(150, self._poll)

    def _run(self, cmd):
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                 env=env, **paths.no_window())
            for raw in iter(p.stdout.readline, b""):
                self.lines.put(raw.decode("utf-8", "replace").rstrip())
            self.code = p.wait()
        except OSError as e:
            self.lines.put(f"Could not start it: {e}")
            self.code = -1

    def _poll(self):
        while not self.lines.empty():
            self.text.insert("end", self.lines.get() + "\n")
            self.text.see("end")
        if self.code is None:
            self.after(150, self._poll)
            return
        self.status.configure(text="Finished." if self.code == 0 else f"Stopped with an error (code {self.code}). "
                              "The messages above say why.")
        self.close_btn.configure(state="normal")

    def _close(self):
        if self.code is None:
            if not messagebox.askyesno("Still working", "This is still running. Close the window anyway? "
                                       "It keeps running in the background.", parent=self):
                return
        self.destroy()
        if self.done:
            self.done(self.code)


# --------------------------------------------------------------------------- the Setup window
class SetupApp:
    def __init__(self, profile_path, root=None):
        self.profile_path = Path(profile_path)
        self.data_dir = self.profile_path.parent
        self.first_run = not self.profile_path.exists()
        self.presets = sw.presets()
        if self.first_run:
            self.applied_preset = self.presets[0][1]
            self.prof = sw.new_profile(self.applied_preset)
            self.before = sw.new_profile()
        else:
            self.applied_preset = None
            self.prof = sw.load(self.profile_path)
            self.before = sw.load(self.profile_path)
        self.groups = country_groups()
        self.all_countries = sorted({c for cs in self.groups.values() for c in cs}, key=_sort_key)
        self.close_after_command = False

        if sys.platform.startswith("win"):
            try:  # sharp text on high-resolution screens
                import ctypes
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except (AttributeError, OSError):
                pass
        self.root = root or tk.Tk()
        self.root.app = self
        self.scale = max(1.0, float(self.root.tk.call("tk", "scaling")) / 1.3333)
        self.root.title(f"DArcane Careers Setup {self._version()}")
        self._set_icon()
        self.root.report_callback_exception = self._error
        self._styles()
        w, h = self.px(1080), self.px(740)
        sw_, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        w, h = min(w, sw_ - 40), min(h, sh - 80)
        self.root.geometry(f"{w}x{h}+{max(0, (sw_ - w) // 2)}+{max(0, (sh - h) // 3)}")
        self.root.minsize(min(self.px(900), w), min(self.px(620), h))
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind_all("<MouseWheel>", self._wheel)
        self.root.bind_all("<Button-4>", self._wheel)
        self.root.bind_all("<Button-5>", self._wheel)

        self.steps = [
            ("Career type", self.step_start),
            ("Job titles", self.step_titles),
            ("Level", self.step_level),
            ("Skills", self.step_skills),
            ("Remote and work from anywhere", self.step_remote),
            ("Countries you would work in", self.step_countries_ok),
            ("Countries to leave out", self.step_countries_out),
            ("Extra points and other places", self.step_points),
            ("Pay, search words and tracker", self.step_pay),
            ("Sites list", self.step_sites),
            ("Daily run and finish", self.step_daily),
        ]
        self.current = None
        self.collectors = []
        self._layout()
        self.go(0)

    # ---- look and feel ---------------------------------------------------
    def px(self, n):
        return int(n * getattr(self, "scale", 1.0))

    def _image(self, name):
        """A picture from the assets folder, at double size on high-resolution screens. None if it can't be shown."""
        assets = paths.RESOURCE_DIR / "assets"
        file = assets / f"{name}@2x.png" if self.px(10) >= 18 else assets / f"{name}.png"  # 2x from 180% scaling up
        try:
            return tk.PhotoImage(file=str(file))
        except tk.TclError:
            return None

    def _help(self):
        """The user guide: the copy installed with the program if there is one, otherwise the guide on GitHub."""
        local = Path(sys.executable).parent / "docs" / "DArcane-Careers-User-Guide.pdf"
        if getattr(sys, "frozen", False) and local.exists():
            self._open(local)
        else:
            import webbrowser
            webbrowser.open(GUIDE_URL)

    def _set_icon(self):
        """The badge in the title bar and taskbar, for this window and every window it opens."""
        assets = paths.RESOURCE_DIR / "assets"
        try:
            if sys.platform == "win32":
                self.root.iconbitmap(default=str(assets / "darcane.ico"))
            else:
                self._icon = tk.PhotoImage(file=str(assets / "darcane.png"))
                self.root.iconphoto(True, self._icon)
        except tk.TclError:
            pass  # no icon file, or Tk can't show it: keep the default icon

    @staticmethod
    def _version():
        try:
            import jobhunt
            return jobhunt.__version__
        except Exception:
            return ""

    def _styles(self):
        st = ttk.Style(self.root)
        for theme in ("vista", "aqua", "clam"):
            if theme in st.theme_names():
                st.theme_use(theme)
                break
        base = tkfont.nametofont("TkDefaultFont")
        base.configure(size=max(10, base.cget("size")))
        tkfont.nametofont("TkTextFont").configure(size=base.cget("size"))
        self.font = base
        fam, size = base.cget("family"), base.cget("size")
        self.bold = tkfont.Font(family=fam, size=size, weight="bold")
        self.head = tkfont.Font(family=fam, size=size + 6, weight="bold")
        st.configure("Head.TLabel", foreground=RED, font=self.head)
        st.configure("Help.TLabel", foreground=BLUE)
        st.configure("Note.TLabel", foreground=GREY)
        st.configure("Bold.TLabel", font=self.bold)
        st.configure("Section.TLabel", font=self.bold, foreground=RED)
        st.configure("Big.TButton", font=self.bold)

    def _layout(self):
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(0, weight=1)
        side = tk.Frame(self.root, background="#FAFAFA", borderwidth=0)
        side.grid(row=0, column=0, rowspan=2, sticky="ns")
        self.logo = self._image("wordmark")
        if self.logo:  # the company logo, always the biggest mark in the window
            tk.Label(side, image=self.logo, background="#FAFAFA").pack(anchor="w", padx=4, pady=(14, 2))
            tk.Label(side, text="Careers Setup", font=self.bold, background="#FAFAFA", fg=PURPLE).pack(anchor="w", padx=14, pady=(0, 10))
        else:
            tk.Label(side, text="DArcane Careers", font=self.bold, background="#FAFAFA", fg=RED).pack(anchor="w", padx=14, pady=(14, 0))
            tk.Label(side, text="Setup", font=self.font, background="#FAFAFA", fg=GREY).pack(anchor="w", padx=14, pady=(0, 10))
        self.nav = []
        for i, (title, _) in enumerate(self.steps):
            lab = tk.Label(side, text=f"{i + 1:>2}.  {title}", anchor="w", font=self.font, background="#FAFAFA",
                           padx=10, pady=4, cursor="hand2", width=27)
            lab.pack(fill="x", padx=4)
            lab.bind("<Button-1>", lambda e, n=i: self.go(n))
            self.nav.append(lab)
        tk.Label(side, text="Your files are in:", font=self.font, background="#FAFAFA", fg=GREY).pack(
            anchor="w", padx=14, pady=(18, 0))
        tk.Label(side, text=f"{self.data_dir.parent}{os.sep}\n{self.data_dir.name}", font=self.font, background="#FAFAFA", fg=GREY,
                 wraplength=self.px(220), justify="left").pack(anchor="w", padx=14)
        ttk.Button(side, text="Open that folder", command=lambda: self._open(self.data_dir)).pack(anchor="w", padx=14, pady=6)
        self.help_icon = self._image("help")  # the wizard means help
        ttk.Button(side, text="Help", image=self.help_icon or "", compound="left", command=self._help).pack(
            anchor="w", padx=14, pady=(18, 0))
        tk.Label(side, text="User guide and support", font=self.font, background="#FAFAFA", fg=GREY).pack(anchor="w", padx=14)

        main = ttk.Frame(self.root, padding=(self.px(20), self.px(14), self.px(20), 0))
        main.grid(row=0, column=1, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(2, weight=1)
        self.header = ttk.Label(main, style="Head.TLabel")
        self.header.grid(row=0, column=0, sticky="w")
        self.help_frame = ttk.Frame(main)
        self.help_frame.grid(row=1, column=0, sticky="ew", pady=(6, 10))
        self.body = ttk.Frame(main)
        self.body.grid(row=2, column=0, sticky="nsew")

        bottom = ttk.Frame(self.root, padding=(self.px(20), self.px(8)))
        bottom.grid(row=1, column=1, sticky="ew")
        ttk.Separator(bottom).pack(fill="x", pady=(0, 8))
        self.state_label = ttk.Label(bottom, style="Note.TLabel")
        self.state_label.pack(side="left")
        self.next_btn = ttk.Button(bottom, text="Next  >", command=self.next, style="Big.TButton")
        self.next_btn.pack(side="right")
        self.back_btn = ttk.Button(bottom, text="<  Back", command=self.back)
        self.back_btn.pack(side="right", padx=6)
        self.save_btn = ttk.Button(bottom, text="Save", command=self.save)
        self.save_btn.pack(side="right", padx=(0, 18))

    # ---- moving between steps --------------------------------------------
    def go(self, n):
        if n == self.current:
            return
        if self.current is not None and not self.collect():
            return
        self.current = n
        for w in list(self.body.winfo_children()) + list(self.help_frame.winfo_children()):
            w.destroy()
        for r in range(6):
            self.body.rowconfigure(r, weight=0, uniform="", minsize=0)
            self.body.columnconfigure(r, weight=0, uniform="", minsize=0)
        self.collectors = []
        title, build = self.steps[n]
        self.header.configure(text=f"Step {n + 1} of {len(self.steps)}: {title}")
        for i, lab in enumerate(self.nav):
            on = i == n
            lab.configure(background=SEL_BG if on else "#FAFAFA", fg=RED if on else "black", font=self.bold if on else self.font)
        build()
        self.back_btn.configure(state="normal" if n > 0 else "disabled")
        self.next_btn.configure(text="Save and close" if n == len(self.steps) - 1 else "Next  >")
        self._show_state()

    def next(self):
        if self.current == len(self.steps) - 1:
            if self.save(finishing=True):
                self._finish()
        else:
            self.go(self.current + 1)

    def back(self):
        if self.current > 0:
            self.go(self.current - 1)

    def collect(self):
        """Copy what is on screen into the profile (in memory). False = stay on this step."""
        for fn in self.collectors:
            if fn() is False:
                return False
        return True

    def _show_state(self):
        self.state_label.configure(text="Not saved yet." if self.first_run else "Click Save to keep your changes.")

    # ---- small helpers for the steps ---------------------------------------
    def help(self, lines):
        for line in lines:
            autowrap(ttk.Label(self.help_frame, text=line, style="Help.TLabel", justify="left")).pack(anchor="w", fill="x")

    def note(self, parent, text, **kw):
        return autowrap(ttk.Label(parent, text=text, style="Note.TLabel", justify="left", **kw))

    def explain(self, parent, title, lines):
        box = tk.Frame(parent, background=BOX_BG, highlightthickness=1, highlightbackground="#C9D6EE")
        tk.Label(box, text=title, font=self.bold, background=BOX_BG).pack(anchor="w", padx=10, pady=(8, 2))
        for line in lines:
            autowrap(tk.Label(box, text=line, font=self.font, background=BOX_BG, justify="left", anchor="w"),
                     margin=8).pack(anchor="w", fill="x", padx=10)
        tk.Frame(box, height=6, background=BOX_BG).pack()
        return box

    def value(self, key, default=None):
        return sw.get(self.prof, tuple(key.split(".")), default)

    def items(self, key):
        return [str(x) for x in (self.value(key) or [])]

    def set_list(self, key, values):
        f = FIELD.get(key)
        sw.put(self.prof, tuple(key.split(".")), sw.as_seq(list(values), f.style if f else "flow"))

    def list_box(self, parent, key, label=None, extra_help=(), height=150, examples=""):
        f = FIELD[key]
        first = GUI_HELP.get(key, f.help)
        lst = ItemList(parent, label or f.label, [first, *extra_help] if first else list(extra_help),
                       self.items(key), height=self.px(height), examples=examples)
        self.collectors.append(lambda: self.set_list(key, lst.values()))
        return lst

    # ---- the steps ------------------------------------------------------------
    def step_start(self):
        self.start_choice = tk.StringVar()
        if self.first_run:
            self.help(["What kind of jobs are you looking for? Pick the one closest to you below.",
                       "It fills in starting answers: job titles, levels, skills and search words.",
                       "You can change every answer in the next steps. Then click Next."])
            self.start_choice.set(str(self.applied_preset))
        else:
            self.help(["Your saved settings are loaded. Nothing changes until you click Save.",
                       "Click Next to go through every step, or click a step on the left to jump to it.",
                       "To start again from a career type, pick one below. It replaces your titles, levels and skills."])
            self.start_choice.set("keep")
        frame = ttk.Frame(self.body)
        frame.grid(row=0, column=0, sticky="new")
        self.body.columnconfigure(0, weight=1)
        ttk.Label(frame, text="Career type", style="Section.TLabel").pack(anchor="w", pady=(0, 6))
        if not self.first_run:
            ttk.Radiobutton(frame, text="Keep my current settings", value="keep", variable=self.start_choice).pack(anchor="w")
            ttk.Label(frame, text="Start again from:", style="Note.TLabel").pack(anchor="w", pady=(8, 0))
        for name, path in self.presets:
            ttk.Radiobutton(frame, text=name, value=str(path), variable=self.start_choice).pack(anchor="w", pady=(6, 0))
            desc = sw.preset_description(path)
            if desc:
                self.note(frame, desc).pack(anchor="w", fill="x", padx=(24, 0))
        self.note(frame, sw.DISCLAIMER.replace("\n", " ")).pack(anchor="w", fill="x", pady=(24, 0))
        self.collectors.append(self._leave_start)

    def _leave_start(self):
        choice = self.start_choice.get()
        if choice in ("", "keep"):
            return True
        path = Path(choice)
        name = next((n for n, p in self.presets if p == path), path.stem)
        if self.first_run:
            if path == self.applied_preset:
                return True
            if sw.changes(sw.new_profile(self.applied_preset), self.prof, DIFF_FIELDS) and not messagebox.askyesno(
                    "Change career type?", f"Start again with the answers for '{name}'? "
                    "The changes you made in the other steps are replaced.", parent=self.root):
                self.start_choice.set(str(self.applied_preset))
                return False
            self.prof = sw.new_profile(path)
            self.applied_preset = path
            return True
        if not messagebox.askyesno("Start again from a career type?",
                                   f"Replace your job titles, levels, skills and search words with the starting answers "
                                   f"for '{name}'?\n\nYour countries, remote settings, sites list and daily run stay "
                                   "the same. Nothing is saved until you click Save.", parent=self.root):
            return False
        sw.apply_preset(self.prof, path, reset=True)
        self.start_choice.set("keep")
        return True

    def step_titles(self):
        self.help(LIST_HELP)
        self.body.columnconfigure(0, weight=3, uniform="titles")
        self.body.columnconfigure(1, weight=2, uniform="titles")
        self.body.rowconfigure(0, weight=3)
        self.body.rowconfigure(1, weight=2)
        self.list_box(self.body, "target_titles", "Job titles you want", height=330,
                      examples="Data Analyst").grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 16))
        self.list_box(self.body, "title_keywords", "Title words", height=150,
                      examples="supply chain").grid(row=0, column=1, sticky="nsew", pady=(0, 10))
        lower = ttk.Frame(self.body)
        lower.grid(row=1, column=1, sticky="nsew")
        lower.columnconfigure(0, weight=1)
        lower.rowconfigure(0, weight=1)
        self.list_box(lower, "lower_priority_title_terms", "Titles to rank lower", height=70,
                      examples="technician").grid(row=0, column=0, sticky="nsew")
        row = ttk.Frame(lower)
        row.grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Label(row, text="Points taken off:").pack(side="left")
        self.lower_points = tk.StringVar(value=str(self.value("lower_priority_points", 15)))
        ttk.Spinbox(row, from_=0, to=100, textvariable=self.lower_points, width=5).pack(side="left", padx=6)
        self.collectors.append(lambda: self._put_int("lower_priority_points", self.lower_points, 0, 100,
                                                     "Points taken off"))

    def step_level(self):
        self.help(LIST_HELP[1:3] + ["Level words are matched in the job title, e.g. senior, lead, manager."])
        self.explain(self.body, "How levels score", [
            "A title with a level you want gets full level points. Stretch: 70%. Fine: 60%. None of these: 40%.",
            "A title with a word that rules it out is dropped, whatever else it matches."]).grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        for c in (0, 1):
            self.body.columnconfigure(c, weight=1)
        self.body.rowconfigure(1, weight=1)
        self.body.rowconfigure(2, weight=1)
        self.list_box(self.body, "seniority_preferred", height=90).grid(row=1, column=0, sticky="nsew", padx=(0, 16), pady=(0, 8))
        self.list_box(self.body, "seniority_acceptable", height=90).grid(row=1, column=1, sticky="nsew", pady=(0, 8))
        self.list_box(self.body, "seniority_stretch", height=90).grid(row=2, column=0, sticky="nsew", padx=(0, 16))
        self.list_box(self.body, "avoid_title_terms", height=90).grid(row=2, column=1, sticky="nsew")

    def step_skills(self):
        self.help(LIST_HELP[1:3] + ["Skills are looked for in the job title and the job description."])
        sat = self.value("keyword_saturation", 8) or 8
        self.explain(self.body, "How skills count", [
            "Each key skill found in a job earns 2 points. Each nice-to-have skill earns 1 point.",
            "A skill counts once, however many times it appears.",
            f"{sat} points earn the full skills score: for example 4 key skills, or 2 key skills and 4 nice-to-haves.",
            "Each phrase that costs points takes 10 points off the job's total score."]).grid(
            row=0, column=0, columnspan=3, sticky="ew", pady=(0, 10))
        for c in range(3):
            self.body.columnconfigure(c, weight=1)
        self.body.rowconfigure(1, weight=1)
        self.list_box(self.body, "keywords_must", "Key skills (2 points each)", height=200,
                      examples="excel").grid(row=1, column=0, sticky="nsew", padx=(0, 12))
        self.list_box(self.body, "keywords_nice", "Nice-to-have skills (1 point each)", height=200,
                      examples="tableau").grid(row=1, column=1, sticky="nsew", padx=(0, 12))
        self.list_box(self.body, "avoid_description_terms", "Phrases that cost points (-10 each)", height=200,
                      examples="commission only").grid(row=1, column=2, sticky="nsew")

    def step_remote(self):
        self.help(["Read the two kinds of remote job below, then answer for each one.",
                   LIST_HELP[1], LIST_HELP[2]])
        self.explain(self.body, "Remote or work from anywhere?", [
            "Remote: you work from home, but the employer says where you must live, "
            "e.g. 'Remote - United States' or 'Remote, EMEA'.",
            "Work from anywhere: a remote job with no place limit, e.g. 'Remote - worldwide' or 'Anywhere'."]).grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        for c in (0, 1):
            self.body.columnconfigure(c, weight=1)
        self.body.rowconfigure(1, weight=1)

        left = ttk.Frame(self.body)
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 20))
        left.rowconfigure(2, weight=1)
        left.columnconfigure(0, weight=1)
        ttk.Label(left, text="1. Remote jobs", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        self.accept_remote = tk.BooleanVar(value=bool(self.value("accept_remote", True)))
        ttk.Checkbutton(left, text="Count remote jobs as a good location",
                        variable=self.accept_remote).grid(row=1, column=0, sticky="w", pady=(4, 8))
        self.list_box(left, "restricted_regions", "Places you can't live or work in", height=120, extra_help=[
            "A remote job open only to people in one of these places is marked 'Region-restricted' and scores lower.",
            "There is no penalty if it is a country you tick in step 6."], examples="united states").grid(
            row=2, column=0, sticky="nsew")
        self.collectors.append(lambda: sw.put(self.prof, ("accept_remote",), bool(self.accept_remote.get())))

        right = ttk.Frame(self.body)
        right.grid(row=1, column=1, sticky="nsew")
        right.rowconfigure(3, weight=1)
        right.columnconfigure(0, weight=1)
        ttk.Label(right, text="2. Work from anywhere jobs", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        row = ttk.Frame(right)
        row.grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Label(row, text="Extra points for work-from-anywhere jobs:").pack(side="left")
        self.remote_bonus = tk.StringVar(value=str(self.value("remote_bonus", 0) or 0))
        ttk.Spinbox(row, from_=0, to=50, textvariable=self.remote_bonus, width=5).pack(side="left", padx=6)
        self.note(right, "0 = no extra points. Given to remote jobs that are not limited to a place you listed in 1.").grid(
            row=2, column=0, sticky="ew", pady=(0, 8))
        self.list_box(right, "unrestricted_hints", "Words that mean work from anywhere", height=120, extra_help=[
            "A location with one of these words is never treated as limited to one place."],
            examples="worldwide").grid(row=3, column=0, sticky="nsew")
        self.collectors.append(lambda: self._put_int("remote_bonus", self.remote_bonus, 0, 50, "Extra points"))

    def _put_int(self, key, var, low, high, what):
        try:
            n = int(float(var.get() or 0))
        except ValueError:
            messagebox.showwarning("Please check a number", f"{what}: type a whole number from {low} to {high}.",
                                   parent=self.root)
            return False
        sw.put(self.prof, tuple(key.split(".")), max(low, min(high, n)))
        return True

    def _picker_note(self, bad):
        if bad:
            self.note(self.body, "Not recognised as countries, so they will be removed when you save: " + ", ".join(bad)).grid(
                row=1, column=0, sticky="ew", pady=(6, 0))

    def step_countries_ok(self):
        self.help(["Click a region on the left to see its countries on the right.",
                   "Tick each country you can work in. On-site and hybrid jobs there score full location points.",
                   "Everywhere except a few? Click Tick every country, then untick the ones you don't want.",
                   "Only want remote jobs? Leave every country unticked."])
        good, bad = known_countries(self.value("countries_favored"))
        picker = CountryPicker(self.body, self.groups, set(good), height=self.px(300))
        picker.grid(row=0, column=0, sticky="nsew")
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(0, weight=1)
        self._picker_note(bad)
        self.collectors.append(lambda: self.set_list("countries_favored", picker.values()))

    def step_countries_out(self):
        self.help(["Tick the countries you don't want jobs in. Jobs located only in these countries are left out of your tracker.",
                   "Click a region on the left to see its countries on the right.",
                   "Everywhere except a few? Click Tick every country, then untick the ones you want to keep.",
                   "Countries you ticked in step 6 can't be ticked here."])
        good, bad = known_countries(self.value("countries_excluded"))
        fav, _ = known_countries(self.value("countries_favored"))
        picker = CountryPicker(self.body, self.groups, set(good), locked={c: "you work here" for c in fav},
                               height=self.px(300))
        picker.grid(row=0, column=0, sticky="nsew")
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(0, weight=1)
        self._picker_note(bad)
        if not bad:
            self.note(self.body, "Hong Kong SAR and Macao SAR are listed on their own in East Asia, next to China. "
                      "Leaving out China does not leave them out: tick them too if you don't want jobs there.").grid(
                row=1, column=0, sticky="ew", pady=(6, 0))
        self.collectors.append(lambda: self.set_list("countries_excluded", picker.values()))

    def step_points(self):
        self.help(["Both lists are optional. Leave them empty if you don't need them.",
                   "To add: click the Add button. To remove: tick the box beside a row, then click Remove ticked.",
                   "When this page looks right, click Next."])
        for c in (0, 1):
            self.body.columnconfigure(c, weight=1)
        self.body.rowconfigure(0, weight=1)
        cur = {}
        for k, v in (self.value("country_bonus") or {}).items():
            c = sw.canonical_country(str(k))
            if c:
                cur[c] = v
        pts = PointsList(self.body, "Extra points by country", [
            "Adds points to jobs in a country, e.g. Portugal +8.",
            "A job gets these points or the work-from-anywhere points, whichever is larger."],
            cur, self.all_countries, height=self.px(260))
        pts.grid(row=0, column=0, sticky="nsew", padx=(0, 20))
        self.collectors.append(lambda: sw.put(self.prof, ("country_bonus",), sw.CommentedMap(pts.values())))
        self.list_box(self.body, "locations_ok", "Other places that suit you", height=260, extra_help=[
            "Words like remote, or a city, e.g. london."], examples="london").grid(row=0, column=1, sticky="nsew")

    def step_pay(self):
        self.help(["Change anything you need, then click Next.",
                   "Search words: click Add for a new box. Tick a box and click Remove ticked to remove it."])
        self.body.columnconfigure(0, weight=1)
        self.body.columnconfigure(1, weight=1)
        self.body.rowconfigure(1, weight=1)

        pay = ttk.Frame(self.body)
        pay.grid(row=0, column=0, sticky="new", pady=(0, 14), padx=(0, 20))
        ttk.Label(pay, text="Minimum salary", style="Section.TLabel").pack(anchor="w")
        row = ttk.Frame(pay)
        row.pack(anchor="w", pady=4)
        ttk.Label(row, text="USD per year:").pack(side="left")
        self.salary = tk.StringVar(value=str(self.value("min_salary_usd", 0) or 0))
        ttk.Spinbox(row, from_=0, to=1000000, increment=5000, textvariable=self.salary, width=10).pack(side="left", padx=6)
        self.note(pay, "0 = ignore pay. Only used when a posting shows a USD amount. Lower pay takes 10 points off.").pack(
            anchor="w", fill="x")
        self.collectors.append(lambda: self._put_int("min_salary_usd", self.salary, 0, 10_000_000, "Minimum salary"))

        out = ttk.Frame(self.body)
        out.grid(row=0, column=1, sticky="new", pady=(0, 14))
        ttk.Label(out, text="Where your tracker (jobs.xlsx) is saved", style="Section.TLabel").pack(anchor="w")
        self.out_file = tk.StringVar(value=str(self.value("files.output_file", "jobs.xlsx") or "jobs.xlsx"))
        shown = tk.StringVar()

        def refresh(*_):
            p = Path(self.out_file.get())
            shown.set(str(p if p.is_absolute() else self.data_dir / p))
        refresh()
        autowrap(ttk.Label(out, textvariable=shown, justify="left")).pack(anchor="w", fill="x", pady=4)
        btns = ttk.Frame(out)
        btns.pack(anchor="w")
        ttk.Button(btns, text="Choose a folder...", command=lambda: self._choose_output(refresh)).pack(side="left")
        ttk.Button(btns, text="Use my DArcane Careers folder",
                   command=lambda: (self.out_file.set("jobs.xlsx"), refresh())).pack(side="left", padx=6)
        self.note(out, "A OneDrive, Google Drive or iCloud folder lets you see it on your phone.").pack(
            anchor="w", fill="x", pady=(4, 0))
        if any(h in str(self.data_dir).lower() for h in sw.SYNC_HINTS):
            ttk.Label(out, text="Warning: your DArcane Careers folder is inside a synced folder. Syncing can damage "
                      "jobhunt.db. Move that folder somewhere that is not synced.", foreground=RED,
                      wraplength=self.px(380)).pack(anchor="w", pady=(4, 0))
        self.collectors.append(lambda: sw.put(self.prof, ("files", "output_file"), self.out_file.get()))

        words = ttk.Frame(self.body)
        words.grid(row=1, column=0, columnspan=2, sticky="nsew")
        words.columnconfigure(0, weight=1)
        words.rowconfigure(0, weight=1)
        lst = self.list_box(words, "workday_search_terms", "Search words for Workday and Oracle sites", height=150,
                            extra_help=["Use a few short words or titles: each one is a separate search on every such site."])
        lst.grid(row=0, column=0, sticky="nsew")

        def fill():
            for term in sw.suggest_workday_terms(self.prof):
                if term.lower() not in {v.lower() for v in lst.values()}:
                    lst.add_row(term)
        lst.add_button("Fill in from my job titles", fill)

    def _choose_output(self, refresh):
        folder = filedialog.askdirectory(parent=self.root, title="Folder for jobs.xlsx", mustexist=True)
        if not folder:
            return
        target = Path(folder) / "jobs.xlsx"
        self.out_file.set("jobs.xlsx" if target.parent.resolve() == self.data_dir.resolve() else str(target))
        refresh()

    # ---- sites list -------------------------------------------------------------
    def step_sites(self):
        import sitetool
        path = sitetool.sites_path(self.profile_path, self.prof)
        self.body.columnconfigure(0, weight=1)
        if not path.exists():
            starter = paths.resource("starter", "sites.csv")
            n = len([r for r in sitetool.read_csv(starter) if r.get("URL")]) if starter.exists() else 0
            self.help(["Your sites list is the list of company career pages DArcane Careers checks.",
                       "You don't have one yet. Choose how to start, then you can add or remove sites."])
            box = ttk.Frame(self.body)
            box.grid(row=0, column=0, sticky="nw")
            if n:
                ttk.Button(box, text=f"Start with the shared list of {n} company sites (recommended)",
                           command=lambda: self._make_sites(path, starter), style="Big.TButton").pack(anchor="w", pady=4)
            ttk.Button(box, text="Start with an empty list", command=lambda: self._make_sites(path, None)).pack(anchor="w", pady=4)
            old = getattr(self, "sites_backup", None)
            if old and Path(old).exists():
                ttk.Button(box, text="Keep the list I had", command=lambda: self._restore_sites(path, old)).pack(anchor="w", pady=4)
                self.note(box, f"A copy of your previous list is in {old}").pack(anchor="w", fill="x", pady=(8, 0))
            return
        self.help(["Your sites list is the list of company career pages DArcane Careers checks.",
                   "Change it in Excel (left) or add one site at a time (right). Then click Next."])
        summary, problems = sitetool.check(path)
        tabs, groups = len(summary["tabs"]), len(summary.get("groups") or [])
        autowrap(ttk.Label(self.body, text=f"{path}\n{summary['rows']} sites ({summary['enabled']} switched on) in "
                           f"{tabs} tab{'s' if tabs != 1 else ''}"
                           + (f" and {groups} group{'s' if groups != 1 else ''}" if groups else "") + ".", justify="left")).grid(
            row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self.body.columnconfigure(0, weight=1, uniform="sites")
        self.body.columnconfigure(1, weight=1, uniform="sites")

        left = ttk.Frame(self.body)
        left.grid(row=1, column=0, sticky="new", padx=(0, 24))
        ttk.Label(left, text="Change the list in Excel", style="Section.TLabel").pack(anchor="w")
        for line in ["1. Click Open in Excel.",
                     "2. Add, change or remove rows. To pause a site, set its Enabled cell to N.",
                     "3. Save the file, then close Excel.",
                     "4. Click Check the list to look for mistakes.",
                     "Optional: the Day column sets which days a site is checked, e.g. Mon or Weekdays (blank = every day)."]:
            autowrap(ttk.Label(left, text=line, style="Help.TLabel", justify="left")).pack(anchor="w", fill="x")
        b = ttk.Frame(left)
        b.pack(anchor="w", pady=6)
        ttk.Button(b, text="Open in Excel", command=lambda: self._open(path)).pack(side="left")
        ttk.Button(b, text="Check the list", command=lambda: self._check_sites(path)).pack(side="left", padx=6)
        ttk.Label(left, text="Start over", style="Section.TLabel").pack(anchor="w", pady=(10, 0))
        autowrap(ttk.Label(left, text="Swap your list for the shared list or an empty one. A copy of your current "
                           "list is kept in the backups folder.", style="Help.TLabel", justify="left")).pack(anchor="w", fill="x")
        ttk.Button(left, text="Start over with a new list...", command=lambda: self._start_sites_over(path)).pack(
            anchor="w", pady=6)

        right = ttk.Frame(self.body)
        right.grid(row=1, column=1, sticky="new")
        ttk.Label(right, text="Add one site", style="Section.TLabel").pack(anchor="w")
        for line in ["1. Paste the address of the company's careers page (the page that lists its jobs).",
                     "2. Check the company name, then click Check and add."]:
            autowrap(ttk.Label(right, text=line, style="Help.TLabel", justify="left")).pack(anchor="w", fill="x")
        form = ttk.Frame(right)
        form.pack(anchor="w", pady=6, fill="x")
        form.columnconfigure(1, weight=1)
        self.site_url, self.site_company = tk.StringVar(), tk.StringVar()
        ttk.Label(form, text="Careers page:").grid(row=0, column=0, sticky="w")
        url_entry = ttk.Entry(form, textvariable=self.site_url)
        url_entry.grid(row=0, column=1, sticky="ew", padx=6, pady=2)
        ttk.Label(form, text="Company name:").grid(row=1, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.site_company).grid(row=1, column=1, sticky="ew", padx=6, pady=2)

        def guess(*_):
            if self.site_url.get().strip() and not self.site_company.get().strip():
                self.site_company.set(sitetool.guess_company(self.site_url.get().strip()))
        url_entry.bind("<FocusOut>", guess)
        self.add_site_btn = ttk.Button(right, text="Check and add", command=lambda: self._add_site(path))
        self.add_site_btn.pack(anchor="w")

        ttk.Label(self.body, text="Messages", style="Bold.TLabel").grid(row=2, column=0, columnspan=2, sticky="w", pady=(14, 2))
        self.site_msgs = tk.Text(self.body, height=7, wrap="word", font=self.font)
        self.site_msgs.grid(row=3, column=0, columnspan=2, sticky="nsew")
        self.body.rowconfigure(3, weight=1)
        self._site_message(f"{len(problems)} problem(s) found in the list. Click Check the list to see them."
                           if problems else "No problems found in the list.")

    def _site_message(self, text):
        self.site_msgs.configure(state="normal")
        self.site_msgs.insert("end", text + "\n")
        self.site_msgs.see("end")
        self.site_msgs.configure(state="disabled")

    def _make_sites(self, path, starter):
        import sitetool
        import xlsxio
        path.parent.mkdir(parents=True, exist_ok=True)
        if starter:
            sitetool.build_xlsx(starter, path)
        else:
            xlsxio.write_sites_template(path)
        n, self.current = self.current, None
        self.go(n)

    def _start_sites_over(self, path):
        if not messagebox.askyesno("Start over with a new list?",
                                   "Next you choose the shared list or an empty one. Your current list is copied to the "
                                   "backups folder first, so nothing is lost.\n\nClose sites.xlsx in Excel first. Continue?",
                                   parent=self.root):
            return
        backup = sw.backup(path)
        try:
            path.unlink()
        except OSError:
            messagebox.showwarning("The list is open", "sites.xlsx is open in Excel. Save and close it, then try again.",
                                   parent=self.root)
            return
        self.sites_backup = backup
        n, self.current = self.current, None
        self.go(n)

    def _restore_sites(self, path, backup):
        import shutil
        shutil.copy2(backup, path)
        n, self.current = self.current, None
        self.go(n)

    def _check_sites(self, path):
        import sitetool
        try:
            summary, problems = sitetool.check(path)
        except Exception as e:  # e.g. a damaged file
            self._site_message(f"Could not read the list: {e}")
            return
        self._site_message(f"Checked {datetime.now():%H:%M}: {summary['rows']} sites ({summary['enabled']} switched on).")
        if not problems:
            self._site_message("No problems found.")
        for p in problems[:50]:
            self._site_message(f"  - {p}")
        if len(problems) > 50:
            self._site_message(f"  ... and {len(problems) - 50} more")

    def _add_site(self, path):
        import sitetool
        url = self.site_url.get().strip()
        if not url:
            self._site_message("Paste a careers page address first.")
            return
        if not self.site_company.get().strip():
            self.site_company.set(sitetool.guess_company(url))
        self.add_site_btn.configure(state="disabled")
        self._site_message(f"Checking {url} ... (needs internet, a few seconds)")
        result = {}

        def work():
            result["found"], result["message"] = sitetool.detect(url)

        def wait():
            if t.is_alive():
                self.root.after(200, wait)
                return
            self.add_site_btn.configure(state="normal")
            self._site_message("  " + result.get("message", ""))
            if result.get("found") == "generic":
                self._site_message("  No known job platform was found. DArcane Careers will read the page directly. If no "
                                   "jobs show up after a run, open the list and set Type to playwright for this site.")
            company = self.site_company.get().strip()
            try:
                tab, row = sitetool.add(path, company, url, "Auto")
                self._site_message(f"Added {company} ({tab} row {row}). Its jobs appear after the next run.")
                self.site_url.set("")
                self.site_company.set("")
            except sitetool.SitesLocked:
                self._site_message("The sites list is open in Excel. Save and close it, then click Check and add again.")
            except ValueError as e:
                self._site_message(f"Not added: {e}")
        t = threading.Thread(target=work, daemon=True)
        t.start()
        self.root.after(200, wait)

    # ---- daily run, browser engine, finish ---------------------------------------
    def step_daily(self):
        import browser
        import scheduler
        self.help(["Both of these are optional, and you can change them here any time.",
                   "When you are done, click Save and close."])
        self.body.columnconfigure(0, weight=1)
        daily = ttk.Frame(self.body)
        daily.grid(row=0, column=0, sticky="w", pady=(0, 18))
        ttk.Label(daily, text="Daily automatic run", style="Section.TLabel").pack(anchor="w")
        self.daily_state = tk.StringVar(value="Now: " + (scheduler.status() or "off"))
        ttk.Label(daily, textvariable=self.daily_state).pack(anchor="w", pady=(2, 4))
        row = ttk.Frame(daily)
        row.pack(anchor="w")
        ttk.Label(row, text="Run every day at:").pack(side="left")
        self.daily_time = tk.StringVar(value="07:30")
        ttk.Entry(row, textvariable=self.daily_time, width=7).pack(side="left", padx=6)
        ttk.Label(row, text="(24-hour time, e.g. 07:30)", style="Note.TLabel").pack(side="left")
        btns = ttk.Frame(daily)
        btns.pack(anchor="w", pady=6)
        ttk.Button(btns, text="Turn on, or change the time", command=self._daily_on).pack(side="left")
        ttk.Button(btns, text="Turn off", command=self._daily_off).pack(side="left", padx=6)
        notes = ["Close Excel before that time, or that day's results go to jobs_latest.xlsx.",
                 "A full run checks every site and can take several hours. You can keep using your computer."]
        if sys.platform == "darwin":
            notes.append("A Mac only runs it if it is awake at that time.")
        for n in notes:
            ttk.Label(daily, text=n, style="Note.TLabel", wraplength=self.px(760), justify="left").pack(anchor="w")

        eng = ttk.Frame(self.body)
        eng.grid(row=1, column=0, sticky="w", pady=(0, 18))
        ttk.Label(eng, text="Browser engine for JavaScript-only sites", style="Section.TLabel").pack(anchor="w")
        ttk.Label(eng, text="Some career sites only show jobs after JavaScript runs. Reading them needs a browser "
                  "engine (about 150 MB, downloaded once). Sites with Type = playwright use it.",
                  wraplength=self.px(760), justify="left").pack(anchor="w", pady=(2, 4))
        if not browser.available():
            ttk.Label(eng, text="Playwright is not installed, so those sites are skipped. Install it with:  "
                      "python -m pip install playwright", style="Note.TLabel").pack(anchor="w")
        elif browser.downloaded():
            ttk.Label(eng, text="Now: downloaded.", style="Note.TLabel").pack(anchor="w")
        else:
            ttk.Label(eng, text="Now: not downloaded yet.", style="Note.TLabel").pack(anchor="w")
            ttk.Button(eng, text="Download the browser engine",
                       command=lambda: CommandWindow(self, "Downloading the browser engine", ["browser-install"])).pack(
                anchor="w", pady=4)

        fin = ttk.Frame(self.body)
        fin.grid(row=2, column=0, sticky="w")
        ttk.Label(fin, text="Finish", style="Section.TLabel").pack(anchor="w")
        ttk.Label(fin, text="Click Save and close. You can open DArcane Careers Setup again whenever you want "
                  "to change something.", style="Help.TLabel", wraplength=self.px(760)).pack(anchor="w")

    def _need_saved(self):
        if self.profile_path.exists():
            return True
        if messagebox.askyesno("Save first?", "The daily run uses your saved settings. Save them now?", parent=self.root):
            return self.save()
        return False

    def _daily_on(self):
        import scheduler
        try:
            hour, minute = scheduler.parse_time(self.daily_time.get())
        except ValueError as e:
            messagebox.showwarning("Please check the time", f"Please {e}.", parent=self.root)
            return
        if not self._need_saved():
            return
        try:
            scheduler.install(self.profile_path, hour, minute)
        except (RuntimeError, OSError) as e:
            messagebox.showerror("Daily run not set up", f"Could not set up the daily run: {e}\n\nYou can still run "
                                 "DArcane Careers by hand. The user guide shows how to schedule it yourself.", parent=self.root)
            return
        self.daily_state.set("Now: " + (scheduler.status() or f"on (daily at {hour:02d}:{minute:02d})"))
        messagebox.showinfo("Daily run is on", f"DArcane Careers will run every day at {hour:02d}:{minute:02d}.",
                            parent=self.root)

    def _daily_off(self):
        import scheduler
        try:
            scheduler.remove()
        except (RuntimeError, OSError) as e:
            messagebox.showerror("Not changed", str(e), parent=self.root)
            return
        self.daily_state.set("Now: " + (scheduler.status() or "off"))

    # ---- saving and closing ---------------------------------------------------
    def _drop_unknown_countries(self):
        for key in ("countries_favored", "countries_excluded"):
            good, _bad = known_countries(self.value(key))
            if [str(x) for x in (self.value(key) or [])] != good:
                self.set_list(key, good)
        bonus = self.value("country_bonus") or {}
        fixed = {sw.canonical_country(str(k)): v for k, v in bonus.items() if sw.canonical_country(str(k))}
        if {str(k): v for k, v in bonus.items()} != fixed:
            sw.put(self.prof, ("country_bonus",), sw.CommentedMap(fixed))

    def unsaved(self):
        return not self.profile_path.exists() or bool(sw.changes(self.before, self.prof, DIFF_FIELDS))

    def save(self, finishing=False):
        if not self.collect():
            return False
        self._drop_unknown_countries()
        exists = self.profile_path.exists()
        diff = sw.changes(self.before, self.prof, DIFF_FIELDS)
        if exists and not diff:
            if not finishing:
                messagebox.showinfo("Nothing to save", "Nothing has changed since you last saved.", parent=self.root)
            return True
        if exists:
            shown = "\n".join(f"- {d}" for d in diff[:14]) + (f"\n... and {len(diff) - 14} more" if len(diff) > 14 else "")
            if not messagebox.askyesno("Save these changes?", shown, parent=self.root):
                return False
        b = sw.backup(self.profile_path)
        sw.save(self.prof, self.profile_path)
        self.before = sw.load(self.profile_path)
        self._refresh_daily_run()
        self.first_run = False
        self._show_state()
        db = self.data_dir / str(self.value("files.db_file", "jobhunt.db") or "jobhunt.db")
        if exists and db.exists() and messagebox.askyesno(
                "Saved", "Your settings are saved" + (f" (the previous version is in {b.parent})" if b else "") + ".\n\n"
                "Re-rank the jobs you already have with the new settings now? Close Excel first. "
                "It takes a minute or two.", parent=self.root):
            self.close_after_command = finishing
            CommandWindow(self, "Re-ranking your jobs", ["--profile", str(self.profile_path), "rescore"],
                          done=self._after_rescore)
            return False if finishing else True
        if not finishing:
            messagebox.showinfo("Saved", "Your settings are saved. New matching jobs appear after the next run.",
                                parent=self.root)
        return True

    def _refresh_daily_run(self):
        """A daily run set up by an older version keeps its old command; rewrite it so it uses the Day column."""
        import scheduler
        try:
            if scheduler.status():
                scheduler.write_launcher(self.profile_path)
        except (RuntimeError, OSError):
            pass

    def _after_rescore(self, code):
        if self.close_after_command:
            self._finish()

    def _finish(self):
        messagebox.showinfo("Setup is complete", "Your settings are saved.\n\nTo search now, use DArcane Careers Run now "
                            "(in the Start menu on Windows), or wait for the daily run. New matching jobs appear in "
                            "jobs.xlsx.\n\nOpen DArcane Careers Setup again whenever you want to change something.",
                            parent=self.root)
        self.root.destroy()

    def close(self):
        try:
            self.collect()
        except Exception:
            traceback.print_exc()
        if self.unsaved():
            ans = messagebox.askyesnocancel("Save before closing?",
                                            "You have changes that are not saved. Save them before closing?", parent=self.root)
            if ans is None:
                return
            if ans and not self.save(finishing=True):
                return
        self.root.destroy()

    # ---- odds and ends ----------------------------------------------------------
    def _open(self, path):
        import sitetool
        path = Path(path)
        try:
            if not path.suffix:  # a folder: make sure it exists before opening it
                path.mkdir(parents=True, exist_ok=True)
            sitetool.open_file(path)
        except OSError as e:
            messagebox.showerror("Could not open it", f"{e}\n\nOpen it yourself: {path}", parent=self.root)

    def _wheel(self, e):
        w = self.root.winfo_containing(e.x_root, e.y_root)
        while w is not None and not hasattr(w, "scroll_owner"):
            w = w.master
        if w is not None:
            step = 1 if (getattr(e, "num", 0) == 5 or getattr(e, "delta", 0) < 0) else -1
            w.scroll_owner.scroll(step)

    def _error(self, exc, value, tb):
        log = self.data_dir / "logs" / "setup-errors.log"
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as fh:
                fh.write(f"==== {datetime.now():%Y-%m-%d %H:%M:%S}\n{''.join(traceback.format_exception(exc, value, tb))}\n")
        except OSError:
            pass
        messagebox.showerror("Something went wrong", f"{value}\n\nThe details are in {log}. "
                             "If it keeps happening, please report it on GitHub (see the user guide).", parent=self.root)

    def run(self):
        self.root.mainloop()


def main(profile_path=None):
    profile_path = Path(profile_path or paths.default_profile())
    _log_without_console(profile_path.parent)
    app = SetupApp(profile_path)
    if os.environ.get("DARCANE_SETUP_SMOKE"):  # used by the automated build checks: open, report, close
        app.root.after(1500, lambda: (print("Setup window opened", flush=True), app.root.destroy()))
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
