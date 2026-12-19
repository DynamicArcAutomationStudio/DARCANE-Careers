# Changelog

All notable changes are listed here. Versions follow [semantic versioning](https://semver.org/).

## [0.3.2] - 2026-12-19

- **Genetics and genomics laboratory career type** in Setup step 1: cytogenetics, molecular diagnostics,
  variant interpretation, genomic analysis, assay development and bioinformatics roles. Counselor, phlebotomy,
  specimen-processing and director titles are left out; general lab areas (chemistry, blood bank and similar)
  rank lower.
- **Logo:** the DArcane logo heads the Setup window's sidebar, the installer's Welcome and Finish pages,
  the README and the user guide's new cover page.
- **Icon:** the DArcane badge is the icon for both Windows programs, the installer file, Settings > Apps,
  the Start menu shortcuts (installer and script install), the Linux menu entries and the Setup window's title bar.
  It also sits at the top right of the installer's other pages.
- **Setup lists:** in a narrow column the item count moves under the Add and Remove ticked buttons, so it is no
  longer cut off (Skills step).
- **Help button** in the Setup window's sidebar: opens the user guide installed with the program, or the guide on GitHub.

## [0.3.1] - 2026-12-16

From the master copy (release 3):

- **Security tab:** the Phenom detection line uses a regular expression, which clears the CodeQL
  "Incomplete URL substring sanitization" alert (a false positive).
- **Titles to rank lower:** new settings `lower_priority_title_terms` and `lower_priority_points` (default 15).
  A matching title stays in the tracker, loses that many points and is flagged "Lower priority".
- **IT infrastructure career type:** data-centre operations and technician titles rank lower; data-centre facility
  roles (cooling, low voltage, power delivery, commissioning, site selection and similar) are dropped.
- **Starter list:** 307 sites in eight tabs: the original list and seven groups, two of them new (Healthcare Services & Analytics, Diagnostic Labs).
  Sites that were unreachable or blocked automated reads were removed, and several sites got the right Type.
- **iCIMS reader** (Type `icims`). In testing, iCIMS sites refused automated reads, so keep them switched off.

In this package:

- Setup step 2 has a **Titles to rank lower** list and the points they lose; the text Setup asks too.
  Starting again from a career type resets them.
- User guide and README updated (new settings, Type list, site counts).

## [0.3.0] - 2026-12-16

From the master copy (release 2):

- **New site readers:** Phenom and Radancy (TalentBrew). Auto recognizes both from the page.
- **Starter list:** 283 sites (was 177), with five new groups: Manufacturing & Industrial, Healthcare & Pharma,
  Tech Startups, Logistics & Supply Chain, Energy & Utilities. Sites that didn't list jobs in testing are in
  sites-needing-work.csv.
- **Groups and days:** new Group and Day columns in sites.xlsx; `darcane run --group NAME`, `--today` and `--day`.
  A blank Day means every day, so existing lists work as before.
- **Quiet sites:** a site with no matching job for 90 days is checked weekly instead of daily, and goes back to daily
  as soon as it has a match (`run.quiet_after_days`, `run.quiet_check_days`, `--include-quiet`).
- **Retired addresses:** jobs from site URLs that are no longer in sites.xlsx are closed at the start of each run.
- **Cleanups:** HTML entities in titles are decoded, and the same job under several language paths shows once.
- **jsonapi POST feeds:** `POST https://host/api?page={page} | {"json": "body"}` in the URL column.
- **Three new career types** in Setup step 1: Software engineering, Finance and accounting, Supply chain and operations.

In this package:

- The daily run uses `run --today`, so it follows the Day column. Saving in Setup updates a daily run set up by an
  older version.
- The shared list's new groups fill the Group column. Check the list reports Day values it doesn't understand.
- POST feed addresses are kept as written when sites are added or checked.
- User guide and README: new site types, groups and days, quiet sites, retired addresses, run times.

## [0.2.2] - 2026-12-15

- Windows setup program: sites of Type `playwright` failed with "Executable doesn't exist", even after downloading
  the browser engine. The packaged app looked for the engine inside its program folder, while the download put it in
  the usual per-user folder (`%LOCALAPPDATA%\ms-playwright`). Both now use the per-user folder, so the engine also
  survives upgrades.
- User guide: where the browser engine is kept, and how to remove it; how to run commands with the Windows setup
  program (full path, in quotes); the Edge "Keep anyway" steps and screenshots as they appear on Windows 11.

## [0.2.1] - 2026-12-15

Fixes from the first Windows 11 test of the Setup window.

- Step 11 (Daily run and finish) was squeezed into a thin strip after visiting step 10. Fixed.
- Step 10 (Sites list): **Start over with a new list...** swaps your list for the shared list or an empty one.
  The old list is copied to the backups folder first, and **Keep the list I had** puts it back.
- The item count under each list now updates as you type.
- The folder shown under "Your files are in" breaks at a folder name instead of mid-word.
- Two backups made in the same second no longer overwrite each other.
- User guide: screenshots of the installer, the Start menu and the Setup window taken on Windows 11.

## [0.2.0] - 2026-12-15

Setup now opens in a window, based on tester feedback on the text version.

- **Setup window** (Windows, macOS, Linux): 11 steps, each headed "Step N of 11" with instructions under it.
  Back and Next on every step, and a list of steps on the left to jump to any of them.
- One box per job title, skill or word. Tick boxes and **Remove ticked** to remove items. Enter adds another box.
- Countries are picked region by region, with **Tick every country** for "everywhere except a few".
  Regions are spelled out: North America, Latin America, European Union, Europe (non-EU), Middle East, Africa,
  South & Central Asia, Southeast Asia, East Asia and Oceania.
- On-screen explanations of how skills and levels score, and of remote versus work-from-anywhere jobs.
- Sites list step: Open in Excel, Check the list, and add one site, with every instruction on screen.
- Starting again from a career type replaces titles, levels, skills and search words, and keeps everything else.
- Windows setup program: a separate `DarcaneCareersSetup.exe` opens the Setup window without a console window.
- The text Setup stays for computers without a screen (`darcane setup --text`). Fixed: `-2,-5` and `-2 5` now remove
  items 2 and 5 (before, only 2 or nothing), and extra spaces and stray leading marks are tidied away.
- User guide: the Setup chapter is rewritten for the window, with new screenshots.
- Regions and countries (from the master copy): the tracker's Region column uses the 10 spelled-out regions, and
  postings naming only a broad area show it spelled out ("Europe, Middle East & Africa"). All 197 countries are
  recognised. Turkey is now Türkiye; Hong Kong SAR and Macao SAR are separate from China (if you leave out China,
  leave them out too). Fixed: Northern Ireland showed as Ireland, and New Mexico as Mexico. Country names in
  profiles accept the old spellings (Turkey, Hong Kong, Macau).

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
