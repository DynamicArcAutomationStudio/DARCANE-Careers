"""Tests for DArcane Careers Setup, the sites tool and the scheduler (no network, no real schedule changes)."""
import csv
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import scheduler  # noqa: E402
import setup_wizard as sw  # noqa: E402
import sitetool  # noqa: E402
import yaml  # noqa: E402


class Scripted(sw.Console):
    """Feeds pre-written answers; fails loudly if the wizard asks more questions than scripted."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.lines = []
        super().__init__(inp=self._inp, out=self.lines.append)

    def _inp(self, prompt):
        self.lines.append(prompt)
        if not self.answers:
            raise AssertionError("wizard asked an unexpected question: " + prompt + "\n" + "\n".join(self.lines[-15:]))
        return self.answers.pop(0)

    @property
    def text(self):
        return "\n".join(self.lines)


def no_extras():
    """Skip the sites/schedule/browser screens so tests only cover the profile questions."""
    return mock.patch.object(sw, "run_extra", lambda *a, **k: None)


class TempDir(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.profile = self.d / "profile.yaml"

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)


class ListEditing(unittest.TestCase):
    def test_add_remove_clear(self):
        io = Scripted(["Data Analyst, Pricing Analyst", "data analyst", "-1", ""])
        self.assertEqual(sw.edit_list(io, ["IT Manager"]), ["Data Analyst", "Pricing Analyst"])
        self.assertIn("Already in the list", io.text)

    def test_remove_range_and_bad_number(self):
        io = Scripted(["-2-3", "-9", ""])
        self.assertEqual(sw.edit_list(io, ["a", "b", "c", "d"]), ["a", "d"])
        self.assertIn("Nothing removed", io.text)

    def test_clear(self):
        self.assertEqual(sw.edit_list(Scripted(["clear", "x", ""]), ["a", "b"]), ["x"])

    def test_remove_several_numbers_however_typed(self):
        for typed in ("-2,5", "-2,-5", "-2, 5", "-2 5", "-2 -5", "-5,2"):
            self.assertEqual(sw.edit_list(Scripted([typed, ""]), ["a", "b", "c", "d", "e"]), ["a", "c", "d"], typed)
        self.assertEqual(sw.edit_list(Scripted(["-4-2", ""]), ["a", "b", "c", "d", "e"]), ["a", "e"])

    def test_spaces_and_stray_marks_are_tidied(self):
        io = Scripted(["Data Analyst,  Pricing   Analyst ,, ,- Ops Lead, * .NET Developer, C++", ""])
        self.assertEqual(sw.edit_list(io, []), ["Data Analyst", "Pricing Analyst", "Ops Lead", ".NET Developer", "C++"])

    def test_map(self):
        io = Scripted(["Japan=5, portugal=10", "-japan", "spain=lots", ""])
        self.assertEqual(sw.edit_map(io, {"portugal": 8}), {"portugal": 10})
        self.assertIn("whole number", io.text)

    def test_country_names_checked(self):
        io = Scripted([])
        self.assertEqual(sw.check_countries(io, ["uk", "Portugal", "portugal", "Narnia", "Germny"]),
                         ["United Kingdom", "Portugal"])
        self.assertIn("'Narnia' is not a country", io.text)
        self.assertIn("Did you mean: Germany", io.text)

    def test_leaving_out_china_mentions_hong_kong_and_macao(self):
        io = Scripted(["china", ""])
        prof = sw.new_profile()
        with mock.patch.object(sw, "SECTIONS", [("x", "X", [sw.Field("countries_excluded", "list", "Out", "", countries=True)])]):
            sw.run_section(io, prof, "x", Path(tempfile.gettempdir()))
        self.assertEqual(list(prof["countries_excluded"]), ["China"])
        self.assertIn("Hong Kong SAR and Macao SAR are separate from China", io.text)

    def test_country_names_match_engine(self):
        import geo
        for typed in ("uk", "UNITED KINGDOM", "deutschland", "Portugal"):
            self.assertIn(sw.canonical_country(typed), geo.GEO)
        self.assertIsNone(sw.canonical_country("Narnia"))

    def test_country_bonus_in_setup(self):
        prof = sw.new_profile()
        io = Scripted(["y", "uk=3, portgual=5", "", "0"])  # lists are skipped below; this answers the other questions
        with mock.patch.object(sw, "edit_list", side_effect=lambda io_, items: items):
            sw.run_section(io, prof, "location", ".")
        self.assertEqual(dict(prof["country_bonus"]), {"United Kingdom": 3})
        self.assertIn("Did you mean: Portugal", io.text)

    def test_int_validation(self):
        self.assertEqual(sw.edit_int(Scripted(["abc", "-1", "12"]), "Value", 0, minimum=0), 12)

    def test_packaged_app_uses_the_usual_browser_folder(self):
        import browser
        import paths
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(paths, "frozen", lambda: True):
            os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
            paths.use_shared_browsers()
            self.assertEqual(os.environ["PLAYWRIGHT_BROWSERS_PATH"], str(paths.browsers_dir()))
            self.assertTrue(str(paths.browsers_dir()).endswith("ms-playwright"))
            tmp = Path(tempfile.mkdtemp())
            (tmp / "chromium-1234").mkdir()
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(tmp)
            paths.use_shared_browsers()  # a folder the user chose is kept
            self.assertEqual(os.environ["PLAYWRIGHT_BROWSERS_PATH"], str(tmp))
            self.assertTrue(browser.downloaded())
            shutil.rmtree(tmp)
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(paths, "frozen", lambda: False):
            os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
            paths.use_shared_browsers()  # running from source: Playwright's own rules apply
            self.assertNotIn("PLAYWRIGHT_BROWSERS_PATH", os.environ)

    def test_time_parsing(self):
        self.assertEqual(scheduler.parse_time("7:30pm"), (19, 30))
        self.assertEqual(scheduler.parse_time("0730"), (7, 30))
        self.assertEqual(scheduler.parse_time("12am"), (0, 0))
        with self.assertRaises(ValueError):
            scheduler.parse_time("25:00")


class FirstRun(TempDir):
    def test_first_run_with_analyst_preset(self):
        names = [p.stem for _, p in sw.presets()]
        self.assertEqual(names[-1], "blank")
        analyst = names.index("analyst") + 1
        answers = [str(analyst)]
        # titles: add one; title words: keep
        answers += ["Logistics Analyst", "", "", "", ""]  # + lower-priority titles (keep) and their points (keep)
        # level: 4 lists kept
        answers += ["", "", "", ""]
        # skills: 3 lists kept
        answers += ["", "", ""]
        # location: remote yes, 4 lists kept, bonus map add, remote bonus
        answers += ["y", "", "united states", "", "", "", "portugal=8", "", "5"]
        # pay: salary keep
        answers += ["0"]
        # workday: suggestion offered ('use it?' -> no), keep list
        answers += ["n", ""]
        # output: keep
        answers += [""]
        with no_extras():
            self.assertEqual(sw.main(self.profile, Scripted(answers)), 0)
        prof = yaml.safe_load(self.profile.read_text(encoding="utf-8"))
        self.assertIn("Logistics Analyst", prof["target_titles"])
        self.assertIn("Supply Chain Analyst", prof["target_titles"])
        self.assertEqual(prof["restricted_regions"], ["united states"])
        self.assertEqual(prof["country_bonus"], {"Portugal": 8})
        self.assertEqual(prof["remote_bonus"], 5)
        self.assertEqual(prof["files"]["output_file"], "jobs.xlsx")
        # comments from the template survive
        self.assertIn("# Full job titles you want", self.profile.read_text(encoding="utf-8"))

    def test_every_list_is_written_under_its_own_key(self):
        """Comments in the template must not end up between a key and its list items."""
        prof = sw.new_profile()
        for _, _, fields in sw.SECTIONS:
            for f in fields:
                if f.kind == "list":
                    sw.put(prof, f.key, sw.as_seq(["x1", "x2"]))
        lines = sw.dump(prof).splitlines()
        for _, _, fields in sw.SECTIONS:
            for f in fields:
                if f.kind == "list":
                    i = next(n for n, ln in enumerate(lines) if ln.startswith(f.key[-1] + ":"))
                    self.assertEqual(lines[i + 1].strip(), "- x1", f"{f.key[-1]} is followed by: {lines[i + 1]!r}")

    def test_profile_loads_in_jobhunt(self):
        import jobhunt
        import scoring
        prof = sw.new_profile(dict((p.stem, p) for _, p in sw.presets())["it-infrastructure"])
        sw.save(prof, self.profile)
        loaded = jobhunt.load_profile(self.profile)
        s = scoring.Scorer(loaded)
        self.assertTrue(s.plausible("IT Operations Manager"))


class Rerun(TempDir):
    def setUp(self):
        super().setUp()
        sw.save(sw.new_profile(dict((p.stem, p) for _, p in sw.presets())["analyst"]), self.profile)

    def test_menu_change_one_thing_and_save_with_backup(self):
        answers = ["1", "Category Analyst", "", "", "", "", "s", "y"]
        with no_extras():
            self.assertEqual(sw.main(self.profile, Scripted(answers)), 0)
        prof = yaml.safe_load(self.profile.read_text(encoding="utf-8"))
        self.assertIn("Category Analyst", prof["target_titles"])
        backups = list((self.d / "backups").glob("profile-*.yaml"))
        self.assertEqual(len(backups), 1)
        self.assertNotIn("Category Analyst", backups[0].read_text(encoding="utf-8"))

    def test_quit_without_saving(self):
        before = self.profile.read_text(encoding="utf-8")
        answers = ["1", "Category Analyst", "", "", "", "", "q", "y"]
        with no_extras():
            sw.main(self.profile, Scripted(answers))
        self.assertEqual(self.profile.read_text(encoding="utf-8"), before)

    def test_no_changes(self):
        io = Scripted(["s"])
        with no_extras():
            sw.main(self.profile, io)
        self.assertIn("No changes to save", io.text)
        self.assertFalse((self.d / "backups").exists())

    def test_output_folder(self):
        folder = self.d / "Synced"
        answers = ["7", str(folder), "y", "s", "y"]
        with no_extras():
            sw.main(self.profile, Scripted(answers))
        prof = yaml.safe_load(self.profile.read_text(encoding="utf-8"))
        self.assertEqual(Path(prof["files"]["output_file"]), folder / "jobs.xlsx")
        self.assertTrue(folder.is_dir())

    def test_changes_summary(self):
        a = sw.load(self.profile)
        b = sw.load(self.profile)
        sw.put(b, ("remote_bonus",), 9)
        self.assertEqual(sw.changes(a, b), ["Bonus points for fully remote jobs: 0 -> 9"])


class Sites(TempDir):
    def setUp(self):
        super().setUp()
        self.csv = self.d / "sites.csv"
        with open(self.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(sitetool.CSV_HEADERS)
            w.writerow(["Acme", "https://boards.greenhouse.io/acme", "Auto", "Tech", ""])
            w.writerow(["Beta", "jobs.lever.co/beta", "lever", "Tech", ""])
            w.writerow(["Gamma Bank", "https://gamma.wd3.myworkdayjobs.com/External", "Auto", "Banks", "note"])
        self.xlsx = self.d / "sites.xlsx"
        self.assertEqual(sitetool.build_xlsx(self.csv, self.xlsx), 3)

    def test_build_has_tabs_and_reads_in_pipeline(self):
        import xlsxio
        sites = xlsxio.read_sites(self.xlsx)
        self.assertEqual(len(sites), 3)
        self.assertEqual({s["sheet"] for s in sites}, {"Tech", "Banks"})
        self.assertEqual(sitetool.check(self.xlsx)[1], [])

    def test_add_and_duplicate(self):
        tab, row = sitetool.add(self.xlsx, "Delta", "https://jobs.ashbyhq.com/delta")
        self.assertEqual((tab, row), ("Tech", 4))
        with self.assertRaises(ValueError):
            sitetool.add(self.xlsx, "Delta again", "https://www.jobs.ashbyhq.com/delta/")
        self.assertEqual(sitetool.check(self.xlsx)[0]["rows"], 4)

    def test_check_finds_problems(self):
        from openpyxl import load_workbook
        wb = load_workbook(self.xlsx)
        ws = wb["Tech"]
        ws.append(["Y", "Bad type", "https://x.example.com/jobs", "monster", ""])
        ws.append(["Y", "Dupe", "https://boards.greenhouse.io/acme/", "Auto", ""])
        ws.append(["Y", "No url", None, "Auto", ""])
        wb.save(self.xlsx)
        problems = sitetool.check(self.xlsx)[1]
        self.assertEqual(len(problems), 3, problems)

    def test_export_round_trip(self):
        out = self.d / "export.csv"
        self.assertEqual(sitetool.export_csv(self.xlsx, out), 3)
        rows = sitetool.read_csv(out)
        self.assertEqual(rows[0]["Category"], "Banks")
        self.assertEqual(rows[1]["URL"], "https://boards.greenhouse.io/acme")

    def test_guess_company(self):
        self.assertEqual(sitetool.guess_company("https://boards.greenhouse.io/acme-corp"), "Acme Corp")
        self.assertEqual(sitetool.guess_company("https://careers.globex.com/jobs"), "Globex")
        self.assertEqual(sitetool.guess_company("https://initech.wd5.myworkdayjobs.com/x"), "Initech")

    def test_locked_file_message(self):
        with mock.patch("openpyxl.workbook.workbook.Workbook.save", side_effect=PermissionError("locked")):
            with self.assertRaises(sitetool.SitesLocked):
                sitetool.add(self.xlsx, "Zeta", "https://jobs.lever.co/zeta")

    def test_interactive_add(self):
        io = Scripted(["1", "https://jobs.lever.co/omega", "", ""])
        with mock.patch.object(sitetool, "detect", return_value=("lever", "Detected platform: lever")):
            sitetool.interactive(io, self.d / "profile.yaml", {"files": {"sites_file": "sites.xlsx"}})
        self.assertIn("Added Omega", io.text)

    def test_groups_and_days(self):
        import xlsxio
        csv2 = self.d / "groups.csv"
        with open(csv2, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(sitetool.CSV_HEADERS)
            w.writerow(["Acme", "https://boards.greenhouse.io/acme", "Auto", "Sites", ""])
            w.writerow(["Pharma Co", "https://jobs.lever.co/pharmaco", "lever", "Healthcare & Pharma", ""])
        out = self.d / "groups.xlsx"
        sitetool.build_xlsx(csv2, out)
        sites = {s["company"]: s for s in xlsxio.read_sites(out)}
        self.assertEqual(sites["Pharma Co"]["group"], "Healthcare & Pharma", "a new group's Category becomes its Group")
        self.assertEqual(sites["Acme"]["group"], "", "the original list has no group")
        summary, problems = sitetool.check(out)
        self.assertEqual((summary["groups"], problems), (["Healthcare & Pharma"], []))
        from openpyxl import load_workbook
        wb = load_workbook(out)
        ws = wb["Healthcare & Pharma"]
        self.assertEqual([c.value for c in ws[1]][-2:], ["Group", "Day"])
        ws.cell(row=2, column=7, value="Mon, Fryday")
        wb.save(out)
        problems = sitetool.check(out)[1]
        self.assertEqual(len(problems), 1)
        self.assertIn("Day 'Mon, Fryday' is not understood", problems[0])

    def test_post_sites_keep_their_address(self):
        url = 'POST https://jobs.example.com/api/search?page={page} | {"q": "analyst"}'
        self.assertEqual(sitetool.normalize_url(url), url)
        self.assertEqual(sitetool.web_address(url), "https://jobs.example.com/api/search?page={page}")
        self.assertEqual(sitetool.url_key(url), ("jobs.example.com", "/api/search"))
        self.assertEqual(sitetool.guess_company(url), "Example")
        tab, row = sitetool.add(self.xlsx, "Example", url, "jsonapi")
        self.assertEqual(sitetool.check(self.xlsx)[1], [])
        self.assertIn(url, [r["url"] for r in sitetool.rows(self.xlsx)])

    def test_presets_keep_lower_priority_titles(self):
        presets = dict((p.stem, p) for _, p in sw.presets())
        it = sw.new_profile(presets["it-infrastructure"])
        self.assertTrue(sw.get(it, ("lower_priority_title_terms",)), "the IT preset's lower-priority titles are kept")
        self.assertEqual(sw.get(it, ("lower_priority_points",)), 15)
        sw.apply_preset(it, presets["analyst"], reset=True)  # starting again from another career type clears them
        self.assertEqual(list(sw.get(it, ("lower_priority_title_terms",))), [])
        self.assertEqual(sw.get(sw.new_profile(), ("lower_priority_points",)), 15)

    def test_every_preset_has_a_name_and_description(self):
        names = {p.stem for _, p in sw.presets()}
        self.assertTrue({"analyst", "it-infrastructure", "software-engineering", "finance-accounting",
                         "supply-chain-operations", "genetics-genomics-lab", "blank"} <= names)
        for name, p in sw.presets():
            self.assertTrue(name and sw.preset_description(p), p)
            prof = sw.new_profile(p)  # every preset loads into the template
            self.assertIsInstance(sw.get(prof, ("target_titles",)), list)

    def test_genetics_lab_titles(self):
        import scoring
        presets = dict((p.stem, p) for _, p in sw.presets())
        s = scoring.Scorer(sw.new_profile(presets["genetics-genomics-lab"]))
        for title in ["Cytogenetics Technologist II", "Clinical Laboratory Scientist - Cytogenetics", "Clinical Variant Scientist",
                      "Variant Curator - Molecular Pathology", "Clinical Laboratory Technologist - Molecular Genetics",
                      "Scientist I, Assay Development", "Associate Genomic Analyst", "Clinical Bioinformatics Scientist"]:
            self.assertGreaterEqual(s.title_score(title), 0.9, title)
        for title in ["Genetic Counselor", "Phlebotomist", "Data Scientist", "Cytotechnologist", "Medical Director, Genetics",
                      "Senior Scientist, Formulation", "Genomics Sales Specialist", "Fish and Wildlife Scientist"]:
            self.assertEqual(s.title_score(title), 0.0, title)
        def lower(title):
            return any(r.search(title.lower()) for r in s.lower_title)
        self.assertTrue(lower("Clinical Laboratory Scientist - Chemistry"), "general lab areas such as chemistry rank lower")
        self.assertFalse(lower("Molecular Microbiology Technologist"), "microbiology keeps full points")

    def test_starter_list_is_valid(self):
        starter = ROOT / "app" / "starter" / "sites.csv"
        rows = sitetool.read_csv(starter)
        self.assertEqual(list(rows[0].keys()) if rows else sitetool.CSV_HEADERS, sitetool.CSV_HEADERS)
        types = sitetool.known_types()
        seen = set()
        for r in rows:
            self.assertTrue(r["URL"].startswith("https://"), r)
            self.assertIn((r["Type"] or "auto").lower(), types, r)
            key = sitetool.url_key(r["URL"])
            self.assertNotIn(key, seen, f"duplicate URL in starter list: {r['URL']}")
            seen.add(key)


class Schedule(TempDir):
    def test_launcher_and_cron_lines(self):
        launcher = scheduler.write_launcher(self.profile)
        self.assertTrue(launcher.exists())
        body = launcher.read_text(encoding="utf-8")
        self.assertIn("run --today", body, "the daily run honours the Day column")
        self.assertIn(str(self.profile), body)
        existing = "0 1 * * * backup.sh\n5 6 * * * /old/run_darcane.sh # darcane-careers\n"
        new = scheduler.cron_lines(existing, launcher, 7, 30)
        self.assertIn("backup.sh", new)
        self.assertEqual(new.count("# darcane-careers"), 1)
        self.assertIn("30 7 * * *", new)
        self.assertEqual(scheduler.cron_lines(new), "0 1 * * * backup.sh\n")

    def test_task_xml(self):
        xml = scheduler.task_xml(Path("C:/Users/A & B/DArcane Careers/run_darcane.cmd"), 7, 5)
        self.assertIn("T07:05:00", xml)
        self.assertIn("A &amp; B", xml)
        self.assertIn("<StartWhenAvailable>true</StartWhenAvailable>", xml)

    @unittest.skipUnless(os.environ.get("DARCANE_TEST_REAL_SCHEDULE") == "1", "changes the real schedule; CI only")
    @unittest.skipUnless(scheduler.WINDOWS or shutil.which("crontab"), "no crontab on this system")
    def test_real_install_and_remove(self):
        scheduler.install(self.profile, 6, 45)
        self.assertTrue(scheduler.status())
        scheduler.remove()
        self.assertIsNone(scheduler.status())


if __name__ == "__main__":
    unittest.main()
