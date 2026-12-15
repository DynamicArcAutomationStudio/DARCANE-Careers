# Changelog

All notable changes are listed here. Versions follow [semantic versioning](https://semver.org/).

## [0.2.0] - 2026-12-15

Setup now opens in a window, based on tester feedback on the text version.

- **Setup window** (Windows, macOS, Linux): 11 steps, each headed "Step N of 11" with instructions under it.
  Back and Next on every step, and a list of steps on the left to jump to any of them.
- One box per job title, skill or word. Tick boxes and **Remove ticked** to remove items. Enter adds another box.
- Countries are picked region by region, with **Tick every country** for "everywhere except a few".
  Regions are spelled out: North America, Latin America, European Union, Europe (non-EU), Middle East, Africa,
  South & Central Asia, Southeast Asia, East Asia and Oceania (`app/country_regions.json`).
- On-screen explanations of how skills and levels score, and of remote versus work-from-anywhere jobs.
- Sites list step: Open in Excel, Check the list, and add one site, with every instruction on screen.
- Starting again from a career type replaces titles, levels, skills and search words, and keeps everything else.
- Windows setup program: a separate `DarcaneCareersSetup.exe` opens the Setup window without a console window.
- The text Setup stays for computers without a screen (`darcane setup --text`). Fixed: `-2,-5` and `-2 5` now remove
  items 2 and 5 (before, only 2 or nothing), and extra spaces and stray leading marks are tidied away.
- User guide: the Setup chapter is rewritten for the window, with new screenshots.

## [0.1.0] - 2026-12-15

First public release.

- Reads career sites on Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Workable, Recruitee, Oracle Cloud HCM,
  Eightfold, SAP SuccessFactors and Adecco, plus ordinary careers pages and JavaScript-only sites (Playwright).
- Site tools: `check`, `diagnose` and `discover` explain why a site returns nothing and suggest fixes.
- Adecco country sites: 35 countries, each replaying the request Adecco's own site makes (`app/adecco_regions.json`).
- Starter list of 177 company career sites that returned jobs in testing, plus 126 that need work.
- Local, deterministic scoring by title, level, skills, location, countries and remote work.
  Country names match in any case and accept common aliases (UK, USA, UAE, Holland, Czech Republic, Korea);
  unrecognised names print a warning. Setup also checks names as you type them.
- A run re-ranks everything by itself when any scoring setting has changed.
- Excel tracker that keeps your Status, Applied Date, Follow-up, Contact and Notes between runs.
- DArcane Careers Setup: a rerunnable question-and-answer setup with starting points for IT leadership and analyst
  roles, profile backups, and a summary of changes before saving.
- Sites list tools: add a site by URL with platform detection, open in Excel, check for problems, export to CSV.
- Daily automatic run (Windows Task Scheduler, cron on macOS and Linux).
- Installers: Windows setup program, Windows script installer for locked-down PCs, macOS/Linux script installer.
- User guide in Markdown, Word and PDF.
