"""Tests for the Setup window (setup_gui.py). The window tests are skipped where no screen is available."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
try:
    import tkinter as tk

    import setup_gui as g
except ImportError:  # Python built without Tk
    g = None
import geo  # noqa: E402
import setup_wizard as sw  # noqa: E402
import yaml  # noqa: E402

HAS_SCREEN = bool(g) and g.can_open()
ASSETS = ROOT / "app" / "assets"


class Icon(unittest.TestCase):
    """The badge is the program's icon: on the two Windows programs, the installer, shortcuts and the Setup window."""

    def test_icon_file_has_every_windows_size(self):
        import struct
        data = (ASSETS / "darcane.ico").read_bytes()
        reserved, kind, count = struct.unpack_from("<HHH", data, 0)
        self.assertEqual((reserved, kind), (0, 1), "darcane.ico is not an icon file")
        sizes = {data[6 + 16 * i] or 256 for i in range(count)}
        self.assertTrue({16, 24, 32, 48, 256} <= sizes, sizes)

    def test_build_files_use_the_icon(self):
        self.assertTrue((ASSETS / "darcane.png").exists())
        spec = (ROOT / "installer" / "darcane.spec").read_text(encoding="utf-8")
        self.assertIn('os.path.join(APP, "assets", "darcane.ico")', spec)
        self.assertEqual(spec.count("icon=ICON"), 2, "both programs get the icon")
        self.assertIn('(os.path.join(APP, "assets"), "assets")', spec, "the Setup window needs the icon files")
        iss = (ROOT / "installer" / "darcane.iss").read_text(encoding="utf-8")
        self.assertIn("SetupIconFile=..\\app\\assets\\darcane.ico", iss)

    def test_logo_files_are_in_place(self):
        """The logo, wizard and badge pictures that the Setup window, installer, README and guide use."""
        import re
        for name in ("wordmark.png", "wordmark@2x.png", "help.png", "help@2x.png"):
            self.assertTrue((ASSETS / name).exists(), name)
        for name in ("darcane-logo.png", "help.png"):
            self.assertTrue((ROOT / "docs" / "images" / name).exists(), name)
        iss = (ROOT / "installer" / "darcane.iss").read_text(encoding="utf-8")
        images = re.findall(r"images\\([\w-]+\.bmp)", iss)
        self.assertEqual(len(images), 6, "three sizes each of the side panel and the small image")
        for name in images:
            self.assertTrue((ROOT / "installer" / "images" / name).exists(), name)


@unittest.skipUnless(g, "Python has no Tk here")
class Helpers(unittest.TestCase):
    def test_every_country_is_in_exactly_one_region(self):
        groups = g.country_groups()
        listed = [c for cs in groups.values() for c in cs]
        self.assertEqual(sorted(listed), sorted(geo.GEO))
        self.assertEqual(len(listed), len(set(listed)))
        self.assertNotIn("Other", groups, "a country in geo.py has no region")

    def test_region_names_and_order(self):
        groups = g.country_groups()
        self.assertEqual(list(groups)[:4], ["North America", "Latin America", "European Union", "Europe (non-EU)"])
        self.assertIn("United Kingdom", groups["Europe (non-EU)"])
        self.assertIn("Ireland", groups["European Union"])
        self.assertIn("India", groups["South & Central Asia"])
        self.assertIn("Thailand", groups["Southeast Asia"])
        self.assertIn("Taiwan", groups["East Asia"])
        self.assertEqual(groups["North America"], ["Canada", "United States"])

    def test_renamed_and_split_countries(self):
        groups = g.country_groups()
        self.assertIn("Türkiye", groups["Europe (non-EU)"])
        self.assertTrue({"China", "Hong Kong SAR", "Macao SAR", "Taiwan"} <= set(groups["East Asia"]))
        self.assertEqual(sw.canonical_country("turkey"), "Türkiye")
        self.assertEqual(sw.canonical_country("hong kong"), "Hong Kong SAR")
        self.assertEqual(len([c for cs in groups.values() for c in cs]), 197)

    def test_clean_list(self):
        self.assertEqual(g.clean_list(["  Data   Analyst ", "data analyst", "", "- Pricing Analyst", ".NET", "C++"]),
                         ["Data Analyst", "Pricing Analyst", ".NET", "C++"])

    def test_known_countries(self):
        good, bad = g.known_countries(["uk", "United Kingdom", "Holland", "Narnia"])
        self.assertEqual(good, ["United Kingdom", "Netherlands"])
        self.assertEqual(bad, ["Narnia"])


@unittest.skipUnless(HAS_SCREEN, "no screen for the Setup window")
class Window(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.profile = self.tmp / "profile.yaml"
        self.patches = [mock.patch.object(g.messagebox, name, return_value=True)
                        for name in ("askyesno", "showinfo", "showwarning", "showerror", "askyesnocancel")]
        for p in self.patches:
            p.start()
        self.root = tk.Tk()
        self.root.withdraw()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        try:
            self.root.destroy()
        except tk.TclError:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def app(self):
        a = g.SetupApp(self.profile, root=self.root)
        self.root.update_idletasks()
        return a

    def widgets(self, a, kind):
        out, todo = [], [a.body]
        while todo:
            w = todo.pop()
            if isinstance(w, kind):
                out.append(w)
            todo.extend(w.winfo_children())
        return out

    def saved(self):
        return yaml.safe_load(self.profile.read_text(encoding="utf-8"))

    def test_first_run_goes_through_every_step_and_saves(self):
        a = self.app()
        self.assertEqual(a.header.cget("text"), f"Step 1 of {len(a.steps)}: Career type")
        for i in range(1, len(a.steps)):
            a.next()
            self.assertTrue(a.header.cget("text").startswith(f"Step {i + 1} of {len(a.steps)}: "))
        self.assertEqual(a.next_btn.cget("text"), "Save and close")
        self.assertTrue(a.save())
        prof = self.saved()
        self.assertTrue(prof["target_titles"], "the first career type fills in job titles")
        import jobhunt
        loaded = jobhunt.load_profile(str(self.profile))
        self.assertEqual(loaded["target_titles"], prof["target_titles"])

    def test_add_and_remove_titles_with_tick_boxes(self):
        a = self.app()
        a.go(1)
        titles = self.widgets(a, g.ItemList)
        lst = next(t for t in titles if t.label == "Job titles you want")
        first, second = lst.rows[0]["text"].get(), lst.rows[1]["text"].get()
        lst.rows[0]["tick"].set(True)
        lst.rows[1]["tick"].set(True)
        lst._update()
        self.assertEqual(str(lst.remove_btn.cget("state")), "normal")
        lst.remove_ticked()
        row = lst.add_row()
        row["text"].set("  Chief   Spreadsheet  Officer ")
        a.go(2)
        a.save()
        saved = self.saved()["target_titles"]
        self.assertNotIn(first, saved)
        self.assertNotIn(second, saved)
        self.assertIn("Chief Spreadsheet Officer", saved)

    def test_enter_adds_a_new_box(self):
        a = self.app()
        a.go(1)
        lst = next(w for w in self.widgets(a, g.ItemList) if w.label == "Job titles you want")
        n = len(lst.rows)
        lst.rows[-1]["text"].set("Something")
        lst._enter(lst.rows[-1])
        self.assertEqual(len(lst.rows), n + 1)

    def test_countries_everywhere_except_and_locked_in_leave_out(self):
        a = self.app()
        a.go(5)
        picker = self.widgets(a, g.CountryPicker)[0]
        picker._set_all(True)
        picker.vars["India"].set(False)
        picker._refresh()
        a.go(6)
        fav = [str(x) for x in a.value("countries_favored")]
        self.assertNotIn("India", fav)
        self.assertEqual(len(fav), len(geo.GEO) - 1)
        out = self.widgets(a, g.CountryPicker)[0]
        out._set_all(True)
        self.assertEqual(out.values(), ["India"], "countries ticked in step 6 can't be left out")
        a.save()
        self.assertEqual(self.saved()["countries_excluded"], ["India"])

    def test_rerun_changes_one_thing_with_backup(self):
        a = self.app()
        a.save()
        a.root.destroy()
        self.root = tk.Tk()
        self.root.withdraw()
        b = self.app()
        self.assertFalse(b.first_run)
        b.go(4)
        b.remote_bonus.set("7")
        b.go(5)
        self.assertTrue(b.unsaved())
        self.assertTrue(b.save())
        self.assertEqual(self.saved()["remote_bonus"], 7)
        self.assertTrue(list((self.tmp / "backups").glob("profile-*.yaml")))
        self.assertFalse(b.unsaved())

    def test_start_again_from_a_career_type_keeps_countries(self):
        a = self.app()
        sw.put(a.prof, ("countries_favored",), sw.as_seq(["Portugal"]))
        a.save()
        a.root.destroy()
        self.root = tk.Tk()
        self.root.withdraw()
        b = self.app()
        blank = next(p for n, p in b.presets if p.stem == "blank")
        b.start_choice.set(str(blank))
        b.go(1)
        b.save()
        prof = self.saved()
        self.assertEqual(prof["target_titles"], [])
        self.assertEqual(prof["countries_favored"], ["Portugal"])

    def test_unknown_countries_are_dropped_on_save(self):
        self.profile.write_text(sw.dump(sw.new_profile()), encoding="utf-8")
        prof = sw.load(self.profile)
        sw.put(prof, ("countries_favored",), sw.as_seq(["uk", "Narnia"]))
        sw.save(prof, self.profile)
        a = self.app()
        a.go(5)
        a.go(6)
        a.save()
        self.assertEqual(self.saved()["countries_favored"], ["United Kingdom"])

    def test_sites_layout_does_not_leak_into_the_last_step(self):
        import sitetool
        a = self.app()
        a.go(9)
        a._make_sites(sitetool.sites_path(a.profile_path, a.prof), g.paths.resource("starter", "sites.csv"))
        a.go(10)
        for c in range(3):
            self.assertIn(a.body.grid_columnconfigure(c)["uniform"], ("", None), "column settings from step 10 leaked")

    def test_start_the_sites_list_over_and_put_it_back(self):
        import sitetool
        a = self.app()
        path = sitetool.sites_path(a.profile_path, a.prof)
        a.go(9)
        a._make_sites(path, g.paths.resource("starter", "sites.csv"))
        before = len(sitetool.rows(path))
        a._start_sites_over(path)
        self.assertFalse(path.exists())
        self.assertTrue(a.sites_backup.exists())
        shared = a.sites_backup
        a._make_sites(path, None)
        empty = len(sitetool.rows(path))  # the empty list holds a few example rows
        self.assertLess(empty, before)
        a._start_sites_over(path)
        a._restore_sites(path, a.sites_backup)
        self.assertEqual(len(sitetool.rows(path)), empty, "putting back restores the list from just before starting over")
        a._start_sites_over(path)
        a._restore_sites(path, shared)
        self.assertEqual(len(sitetool.rows(path)), before)

    def test_window_shows_the_badge(self):
        a = self.app()
        if sys.platform != "win32":  # Windows takes the .ico file and keeps no image to look at
            self.assertEqual((a._icon.width(), a._icon.height()), (256, 256))

    def test_sidebar_shows_the_logo_and_help(self):
        a = self.app()
        self.assertIsNotNone(a.logo, "the company logo heads the sidebar")
        self.assertIsNotNone(a.help_icon)
        with mock.patch("webbrowser.open") as browse:
            a._help()
        browse.assert_called_once_with(g.GUIDE_URL)

    def test_lower_priority_titles(self):
        a = self.app()
        a.go(1)
        lower = next(w for w in self.widgets(a, g.ItemList) if w.label == "Titles to rank lower")
        lower.add_row("technician")
        a.lower_points.set("20")
        a.go(2)
        a.save()
        prof = self.saved()
        self.assertEqual((prof["lower_priority_title_terms"], prof["lower_priority_points"]), (["technician"], 20))

    def test_points_by_country(self):
        a = self.app()
        a.go(7)
        pts = self.widgets(a, g.PointsList)[0]
        pts.add_row("Portugal", 8)
        a.go(8)
        a.save()
        self.assertEqual(self.saved()["country_bonus"], {"Portugal": 8})


if __name__ == "__main__":
    unittest.main()
