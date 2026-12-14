---
title: DArcane Careers User Guide
subtitle: Find jobs on company career sites and rank them for you
---

# About this guide

DArcane Careers checks the career pages of the companies you choose, scores every job against what you are
looking for, and keeps the best matches in an Excel tracker on your own computer.

This guide covers:

- **Installing** on Windows, macOS and Linux, including the security warnings you may see
- **Setting up** what you are looking for, and changing it later
- **Daily use** of the tracker
- **Troubleshooting**
- **Reference** for advanced users: every file, setting and column

DArcane Careers is free software under the GNU General Public License v3. It comes with **no warranty**.
Support is through GitHub only (see [Getting help](#getting-help)).

# Before you start

| You need | Details |
|---|---|
| A computer | **Windows 11**; Windows 10 works but is best effort. **macOS 14 (Sonoma)** or newer. **Linux:** Ubuntu 22.04, 24.04 or 26.04, or Debian 12 or 13. |
| Disk space | About 200 MB for the program. About 150 MB more for the optional browser engine. |
| Internet | To install, and each time DArcane Careers checks the career sites. |
| Excel, or another spreadsheet app | To read your tracker. LibreOffice and Numbers also work. Google Sheets can open it after you upload it. |
| Python 3.11 or newer | **Only** for the script installers (company Windows PCs, macOS, Linux). The Windows setup program includes everything it needs. |

**Which installer?**

| Your computer | Use |
|---|---|
| Your own Windows PC | [The Windows setup program](#windows-setup-program) |
| A company Windows PC, or the setup program was blocked | [The Windows script installer](#windows-script-installer) |
| Mac | [macOS](#macos) |
| Linux | [Linux](#linux) |

# Installing

All installers work without administrator rights and install for your user account only.
Your own files always go in a folder called **DarcaneCareers** in your home folder, which updates and uninstalling never touch.
Your home folder is the folder named after your user account. For example, for a user named user12:

| Computer | Your files |
|---|---|
| Windows | `C:\Users\user12\DarcaneCareers` |
| Mac | `/Users/user12/DarcaneCareers` |
| Linux | `/home/user12/DarcaneCareers` |

## Windows setup program

1. Go to the project's **Releases** page on GitHub and download `DArcane-Careers-Setup-<version>.exe`.

2. **Your browser may warn you** that the file "isn't commonly downloaded". This happens with any new program that
   few people have downloaded yet. In Microsoft Edge, select **…** next to the warning, then **Keep**, then
   **Show more**, then **Keep anyway**.

   ![Browser download warning](images/win-edge-download.png)

3. Double-click the downloaded file. Windows may show a blue box titled **Windows protected your PC**.
   This is Microsoft Defender SmartScreen. It appears because the installer is not code-signed, which costs money
   every year that a free project doesn't have. Select **More info**, check that the app name is the DArcane Careers setup file,
   then select **Run anyway**.

   ![Windows protected your PC](images/win-smartscreen.png)

   If you want to be sure the file is genuine, compare its checksum with the release's `SHA256SUMS.txt`.
   In PowerShell: `Get-FileHash .\DArcane-Careers-Setup-<version>.exe`

4. Follow the installer: accept the license, then **Install**. Leave **Start DArcane Careers Setup now** ticked and select **Finish**.

   ![The DArcane Careers installer](images/win-installer.png)

5. DArcane Careers Setup opens in a window. Continue with [Setting up DArcane Careers](#setting-up-darcane-careers).

The installer adds a **DArcane Careers** folder to your Start menu:

| Item | What it does |
|---|---|
| DArcane Careers Setup | Change what DArcane Careers looks for, your sites list, the daily run |
| DArcane Careers Run now | Check all career sites now |
| My DArcane Careers files | Opens your DarcaneCareers folder with your tracker |
| DArcane Careers User Guide | This guide |
| Uninstall DArcane Careers | Removes the program; keeps your files |

**If Windows blocks it completely:** on company PCs you may see *"This app has been blocked by your system administrator"*
or *"Your organization used App Control for Business to block this app"*. There is no button to get past these, and you
should not try. Use the [Windows script installer](#windows-script-installer) instead, or ask your IT team.

![Blocked by your organization](images/win-blocked-by-policy.png)

## Windows script installer

Use this on company PCs, or if the setup program was blocked. It installs the same DArcane Careers using Python.

**Step 1: install Python** (skip if you already have Python 3.11 or newer)

1. Go to <https://www.python.org/downloads/> and download the newest Python for Windows.
2. Run it. On the first screen, **tick "Add python.exe to PATH"**, then select **Install Now**.
3. If your company PC does not let you install Python, ask your IT team for Python 3.11 or newer.

**Step 2: install DArcane Careers**

1. On the project's **Releases** page, download `darcane-careers-<version>.zip`.
2. Right-click the zip file, select **Extract All…**, then **Extract**.
3. In the extracted folder, open **installer** and double-click **install.cmd**.
4. A black window shows the progress. The first install downloads the libraries DArcane Careers uses and takes a minute or two.
5. DArcane Careers Setup starts in the same window when it's done.

The script installer adds the same Start menu items as the setup program, except the user guide.

**Messages you may see**

| Message | What it means | What to do |
|---|---|---|
| *Windows protected your PC* when opening install.cmd | SmartScreen, as above | **More info → Run anyway** |
| *Python 3.11 or newer was not found* | Python is missing, too old, or not on PATH | Do step 1, then close the window and run install.cmd again |
| *Python was not found; run without arguments to install from the Microsoft Store* | Typing `python` opened Windows' shortcut to the Store, not real Python | Install Python from python.org as in step 1 |
| *running scripts is disabled on this system* | You ran `install.ps1` directly, and PowerShell blocks scripts by default | Double-click **install.cmd** instead. It allows the script for this one run only |
| *A private environment could not run on this PC* | Company security blocks programs in your user folders | Nothing. The installer switches to another method by itself |
| *This program is blocked by group policy* | Company security blocks Python itself | Ask your IT team; DArcane Careers cannot run without Python |
| Errors mentioning *SSL*, *certificate* or *proxy* | A company network is inspecting web traffic | Try from a home network, or ask IT for the proxy settings for Python's pip |

![PowerShell script blocking message](images/win-execution-policy.png)

## macOS

1. Install Python 3.11 or newer from <https://www.python.org/downloads/> (the macOS installer).
   The `python3` that comes with macOS is too old.
2. On the project's **Releases** page, download `darcane-careers-<version>.zip`, then double-click it in **Downloads** to unzip it.
3. Open **Terminal** (Applications → Utilities → Terminal) and type, pressing Return after each line:

   ```sh
   cd ~/Downloads/darcane-careers-*
   sh installer/install.sh
   ```

4. DArcane Careers Setup starts when the install is done.

You'll find **DArcane Careers Setup** and **DArcane Careers Run now** in **Applications → DArcane Careers** in your home folder. Double-click them.
They open in Terminal. The `darcane` command is in `~/.local/bin`.

On a Mac, the daily run only happens if the Mac is awake at that time.

## Linux

1. Install Python and its environment tool. On Ubuntu or Debian:

   ```sh
   sudo apt install python3 python3-venv
   ```

2. Download `darcane-careers-<version>.zip` from **Releases**, unzip it, and in a terminal run `sh installer/install.sh` from that folder.
3. **DArcane Careers Setup** and **DArcane Careers Run now** appear in your applications menu. The command is `~/.local/bin/darcane`.

The browser engine needs some system libraries on Linux. If browser-type sites fail, install them once with:

```sh
sudo ~/.local/share/darcane-careers/venv/bin/python -m playwright install-deps chromium
```

## Installing with one command

People who are comfortable in a terminal can install the newest version without downloading anything by hand.
The commands are in the project's README. They download and run the same installer scripts.

# Setting up DArcane Careers

DArcane Careers Setup asks what you are looking for and writes your answers to `profile.yaml` in your DarcaneCareers folder.

## How to answer

- Each question shows what you have now. **Press Enter to keep it.**
- For yes/no questions, the capital letter is the default: `[Y/n]` means Enter = yes.
- **Lists** (titles, skills, countries) are shown numbered:

| Type | Does |
|---|---|
| `Data Analyst, Pricing Analyst` | Adds both. Separate items with commas |
| `-3` | Removes item 3 |
| `-2-5` | Removes items 2 to 5 |
| `clear` | Empties the list |
| `?` | Shows the whole list when it is long |
| Enter on its own | Finished with this list |

![A list question in DArcane Careers Setup](images/setup-list.png)

## The first time

1. **Pick a starting point.** It fills in typical titles, levels and skills, which you then adjust:
   *IT infrastructure and service management leadership*, *Supply chain, data and pricing analyst*, or *Start from scratch*.
2. **Answer each section** (described below).
3. **Sites list:** choose whether to start with the shared list of company career sites. You can add and remove sites at any time.
4. **Daily run:** choose whether DArcane Careers runs by itself each day, and at what time.
5. **Browser engine:** a one-time 150 MB download for sites built entirely in JavaScript. Say yes unless your disk is nearly full.

![Choosing a starting point](images/setup-start.png)

## What each section means

| Section | Questions | Tips |
|---|---|---|
| **Job titles** | Titles you want; title words | Full titles score highest. Title words give partial credit, so "supply chain" also catches "Supply Chain Planner". |
| **Level and seniority** | Levels you want; levels that are fine; stretch levels; words that rule a title out | Put "intern" or "sales" in *rule out* to drop those jobs completely. |
| **Skills and keywords** | Key skills; nice-to-have skills; phrases that cost points | Looked for in the job description. Key skills count double. Each "costs points" phrase found takes 10 points off. |
| **Location and remote work** | Remote counts?; places that suit you; regions you can't work from; countries to favor or leave out; bonus points | "Regions you can't work from" flags remote jobs limited to, say, the United States. Countries to leave out drop on-site jobs there. Country names are checked: type `??` to see the countries DArcane Careers recognizes. |
| **Pay** | Minimum salary in USD | The salary floor only applies when a posting states a USD figure. |
| **Search terms for Workday sites** | Search terms | Workday and Oracle sites have thousands of jobs, so DArcane Careers searches them. Setup suggests terms from your titles. |
| **Where your tracker is saved** | Folder for jobs.xlsx | Pick a OneDrive, Google Drive or iCloud folder to read it on your phone. See [Your tracker on your phone](#your-tracker-on-your-phone). |

## Changing your settings later

Open **DArcane Careers Setup** again. You get a menu, so you only visit the parts you want to change:

```
What would you like to change?
   1  Job titles
   2  Level and seniority
   3  Skills and keywords
   4  Location and remote work
   5  Pay
   6  Search terms for Workday sites
   7  Where your tracker is saved
   8  Sites list (add a site, open in Excel, check)
   9  Daily automatic run
  10  Browser engine for JavaScript-only sites
   A  Go through every question
   S  Save and finish
   Q  Quit without saving
```

When you choose **S**, Setup lists your changes and asks before saving. Your previous settings are copied to the
`backups` folder first. Setup then offers to **re-rank the jobs you already have**, so the tracker reflects your new
settings straight away. Close Excel first.

![The Setup menu](images/setup-menu.png)

# Using DArcane Careers day to day

## Running it

- **Automatically:** if you switched on the daily run, DArcane Careers runs at your chosen time. On Windows it catches up
  when your PC was asleep or off at that time.
- **By hand:** **DArcane Careers Run now** in the Start menu (Windows), Applications → DArcane Careers (Mac), your applications menu (Linux),
  or `darcane run` in a terminal.

On Windows, DArcane Careers stops the PC from going to sleep while a run is in progress, then lets it sleep again.

A full run with the starter list takes **3 to 5 hours**, mostly because Workday sites limit how fast they answer and DArcane Careers waits politely between retries. Use `--batch 40` to check part of the list per run instead. While it runs
you'll see one line per site: `ok` with the number of jobs, or `FAIL` with the reason.

**Close jobs.xlsx in Excel before a run.** If it's open, DArcane Careers can't update it and saves that run's results to
`jobs_latest.xlsx` next to it instead.

## Reading your tracker

Open **jobs.xlsx** in your DarcaneCareers folder (or the folder you chose in Setup). The best matches are at the top.

![The jobs.xlsx tracker](images/tracker.png)

| Column | Meaning |
|---|---|
| Score | 0–100. How well the job matches your settings |
| Status | Your progress. Pick from the list: New, Interested, Applied, Phone Screen, Interview, Offer, Rejected, Withdrawn, Not a fit |
| Company, Title | From the posting |
| Region, Country, City | Where the job is, worked out from the posting's location (Region: NAM, LATAM, EMEA or ASPAC) |
| Remote | Y when the posting says it's remote |
| Flags | Notes from the scoring. See the table below |
| Link | Opens the job posting |
| Posted, First Seen | When the job was posted (if the site says) and when DArcane Careers first saw it |
| Applied Date, Follow-up, Contact, Notes | Yours to fill in. Applied Date fills itself in the first time Status shows you applied |
| Job ID | The app's reference for the job. Don't change it |

Three more columns are hidden: **Location (raw)** as the site wrote it, **Why Scored** (how the score was made up and which
of your skills were found) and **AI Note** (not used by this version). Right-click the column letters and choose **Unhide** to see them.

**Your typing is safe.** Status, Applied Date, Follow-up, Contact and Notes are read back before every run and kept.
Jobs you have worked on stay in the tracker even after the posting closes. Change the other columns as much as you like,
but DArcane Careers rewrites them on each run.

**Flags**

| Flag | Meaning |
|---|---|
| Region-restricted | A remote job limited to a region you said you can't work from |
| Location mismatch | An on-site job somewhere not in your places or favored countries |
| Location unknown | The posting gave no location DArcane Careers could read |
| Excluded country | Located only in a country you chose to leave out (these usually stay out of the tracker) |
| Preferred country | In a country you gave bonus points |
| Remote bonus | A remote job, open outside a single region, that earned your remote bonus |
| Excluded title | The title contains one of your *rule out* words |
| Avoid-term in description | The description contains a phrase that costs points |
| Below salary floor | The stated salary is under your minimum |
| Title-only score | The site gave no description, so only the title was scored |

## Managing your sites list

Your list is **sites.xlsx** in your DarcaneCareers folder. Change it in Setup (menu item *Sites list*) or in Excel.

**Add a site in Setup:** choose *Add a site*, then paste the address of the page that **lists** the jobs.
DArcane Careers checks which hiring platform the site uses and adds it.

**Edit in Excel:** each tab is a group of sites (for example Banks or Tech). Columns:

| Column | What to put |
|---|---|
| Enabled | `Y` to check the site, `N` to skip it |
| Company | Any name you like |
| URL | The page that lists the jobs |
| Type | Usually `Auto`. See below |
| Notes | Anything. DArcane Careers ignores it |

| Type | Use for |
|---|---|
| Auto | Almost everything. DArcane Careers works out the platform |
| greenhouse, lever, ashby, workday, smartrecruiters, workable, recruitee | Force a common hiring platform, if Auto picks the wrong one |
| oracle_hcm, eightfold, sf_rmk | Oracle Cloud HCM, Eightfold and SAP SuccessFactors career sites, which Auto can't always recognize |
| adecco, jsonapi | Adecco's country job sites (35 countries supported), and sites that load their jobs from a simple data feed |
| generic | An ordinary careers page that isn't on a known platform |
| playwright | Sites that show no jobs until JavaScript runs. Needs the browser engine |

**Adecco sites in other languages:** Adecco sites in Italy, Germany, France, Spain, Belgium and the Netherlands list many
jobs, but few reach your tracker, because their titles are in the local language and your title rules are in English.
Add local-language titles and title words in Setup if you want those jobs.

**A site returns no jobs?** Run `darcane diagnose <url>`. It explains what it found and suggests a fix, such as the
right Type. `darcane check` does the same for every site at once and writes `site_check.xlsx`.

After editing, run **Setup → Sites list → Show problems** to catch typos and duplicates.

## Your tracker on your phone

DArcane Careers can't run on a phone, but your tracker can sync to one:

1. In Setup, under *Where your tracker is saved*, choose a OneDrive, Google Drive or iCloud folder.
2. Open jobs.xlsx in the Excel app on your phone. You can read jobs and update Status and Notes.

- **Don't edit on your phone while a run is in progress.** The sync can create a conflicting copy.
- **Keep your DarcaneCareers folder itself out of synced folders.** Syncing can damage the database (`jobhunt.db`).
  Only the tracker should move.

## Updating

Run the installer for the new version. Your files are kept.

- **Windows setup program:** download and run the new `DArcane-Careers-Setup-<version>.exe`.
- **Script installers:** run `install.cmd` or `install.sh` again. Without a downloaded copy, they fetch the newest release.

## Uninstalling

- **Windows:** Start menu → DArcane Careers → **Uninstall DArcane Careers**, or Settings → Apps.
- **macOS and Linux:** run `sh "<program folder>/uninstall.sh"` (folders are listed in [Where everything is](#where-everything-is)).

Uninstalling removes the program, its shortcuts and the daily run. **Your DarcaneCareers folder is kept.** Delete it yourself if you no longer need it.

# Troubleshooting

| Problem | What to do |
|---|---|
| **Windows protected your PC** | SmartScreen warns about any unsigned program. **More info → Run anyway**. See [Windows setup program](#windows-setup-program). |
| **Windows Security says a threat was found** in DArcane Careers | Packaged Python apps are sometimes wrongly flagged. Don't turn off your antivirus. Check the file's checksum against `SHA256SUMS.txt`, report it in a GitHub issue, and use the script installer meanwhile. |
| **Blocked by your organization / administrator** | Company policy. Use the [script installer](#windows-script-installer) or ask IT. |
| **"The sites list is open in Excel"** | Close sites.xlsx in Excel and try again. |
| **Results went to jobs_latest.xlsx** | jobs.xlsx was open during the run. Close Excel. The next run writes to jobs.xlsx again. |
| **A site shows FAIL in every run** | Open the URL in your browser. If the jobs page moved, update the URL. If jobs only appear after the page loads, set Type to `playwright`. |
| **A site says it was rate-limited (429)** | The site asked DArcane Careers to slow down. It retries more slowly next run. Nothing to do unless it continues for days. |
| **Too many jobs I don't want** | Add words to *rule out* in Setup, or raise `min_score_export` in profile.yaml. |
| **Jobs I expected are missing** | Check the company is in your sites list and enabled; add titles or title words in Setup; for Workday sites, add search terms. |
| **The daily run didn't happen** | Windows: the PC must be on, or it runs as soon as you start it. Mac: it must be awake at that time. Check `logs/scheduled.log`. Setup → Daily run shows the next run time. |
| **"No profile found"** | Run DArcane Careers Setup first. |
| **Browser-type sites fail on Linux** | Install the browser's system libraries; see [Linux](#linux). |

If you're still stuck, open an issue on GitHub (see [Getting help](#getting-help)) and include the last lines of `logs/jobhunt.log`.
Remove anything personal first.

# Reference for advanced users

## Where everything is

| | Windows | macOS | Linux |
|---|---|---|---|
| **Your files** | `%USERPROFILE%\DarcaneCareers` | `~/DarcaneCareers` | `~/DarcaneCareers` |
| Program (setup program) | `%LOCALAPPDATA%\Programs\DArcane Careers` | n/a | n/a |
| Program (script installer) | `%LOCALAPPDATA%\DarcaneCareers` | `~/Library/Application Support/DarcaneCareers` | `~/.local/share/darcane-careers` |
| Command | Start menu items | `~/.local/bin/darcane` | `~/.local/bin/darcane` |

Set the environment variable **DARCANE_HOME** to keep your files somewhere else, or use `--profile <path>` on any command;
data files are read from the folder that holds the profile.

**Your DarcaneCareers folder**

| File or folder | What it is | Safe to edit? |
|---|---|---|
| `profile.yaml` | Your settings | Yes. Setup is easier |
| `sites.xlsx` | Career sites to check | Yes, in Excel |
| `jobs.xlsx` | Your tracker | Yes: the tracking columns are kept |
| `jobs_latest.xlsx` | Results of a run made while jobs.xlsx was open in Excel | Yes. Delete it once you've seen it |
| `jobhunt.db` | SQLite database of every job and site seen | No. Delete it to start over (you lose tracking not in jobs.xlsx) |
| `backups/` | Earlier versions of profile.yaml (made by Setup) and of jobs.xlsx (the last 14, made before each run) | Yes |
| `logs/jobhunt.log` | Detailed log of every run | Read only |
| `logs/scheduled.log` | Output of the daily run | Read only |
| `run_darcane.cmd` / `.sh` | Started by the daily run | Recreated by Setup |

## Commands

Run `darcane --help` or `darcane <command> --help` for the full list.

| Command | Options |
|---|---|
| `darcane setup` | The default when no command is given |
| `darcane run` | `--batch N`: check only N sites, oldest first. `--all`: every site. `--only TEXT`: sites whose name or URL contains TEXT. `--redetect`: re-check each site's platform. `--rescore`: also re-rank stored jobs |
| `darcane rescore` | Re-rank stored jobs after changing settings. No internet. (A run also re-ranks everything by itself when your scoring settings have changed) |
| `darcane check [--only TEXT] [--browser]` | Test every site without saving anything; writes `site_check.xlsx` with suggested fixes |
| `darcane diagnose <url> [--browser]` | Explain why one URL does or doesn't work |
| `darcane discover [--only TEXT] [--all]` | For sites returning nothing, open them in the browser engine and report which hiring platform they use. Writes `discovery.xlsx` |
| `darcane dump` | Write every job in the database to `jobs_all.xlsx`, including low scores |
| `darcane sites add <url> [--company NAME]` | Add a site, detecting its platform |
| `darcane sites check` | List problems. Exit code 1 if any |
| `darcane sites open` | Open sites.xlsx |
| `darcane sites export [file.csv]` | Write the list as CSV, in the format of the shared list |
| `darcane schedule [status \| on HH:MM \| off]` | The daily run |
| `darcane browser-install` | Download the browser engine |
| `darcane init` | Create an empty sites.xlsx template |

Global options: `--profile <path>`, `--pause` (wait for Enter before closing), `--version`.

## profile.yaml

Every key, matched case-insensitively. Lists can be written `[a, b]` or one `- item` per line.

| Key | Default | Meaning |
|---|---|---|
| `files.sites_file` | sites.xlsx | Sites list. Relative to the DarcaneCareers folder, or a full path |
| `files.output_file` | jobs.xlsx | The tracker. Can be a full path, e.g. in OneDrive |
| `files.db_file` | jobhunt.db | Database. Keep it out of synced folders |
| `run.batch_size` | 0 | Sites per run; 0 = all. With e.g. 120, runs rotate through the list |
| `run.threads` | 8 | Sites checked at once. Requests to the same site are still spaced out |
| `run.per_host_delay_sec` | 0.7 | Pause between requests to one site. Please don't lower it |
| `run.min_score_export` | 35 | Jobs scoring below this stay out of the tracker |
| `run.detail_fetch_min_title_score` | 0.30 | Full descriptions are only downloaded for titles at least this plausible (0–1) |
| `run.generic_max_links` | 40 | Job links followed on an ordinary careers page |
| `run.max_jobs_per_site` | 3000 | Safety limit per site |
| `run.stale_after_days` | 0 | 0 keeps closed jobs you have worked on; others leave the tracker |
| `target_titles` | | Full titles you want |
| `title_keywords` | | Words giving partial title credit |
| `seniority_preferred` / `_acceptable` / `_stretch` | | Level words, best to least |
| `avoid_title_terms` | intern, ... | Titles containing these are dropped |
| `keywords_must` / `keywords_nice` | | Skills in title and description, weight 2 / 1 |
| `keyword_saturation` | 8 | Weighted hits that earn the full keyword score |
| `avoid_description_terms` | | −10 points each when found |
| `accept_remote` | true | Remote jobs count as a location match |
| `locations_ok` | remote, worldwide, anywhere | On-site locations that suit you |
| `restricted_regions` | | Remote jobs limited to only these get the Region-restricted flag |
| `unrestricted_hints` | worldwide, ... | Words showing a remote job is open everywhere |
| `countries_favored` / `countries_excluded` | | Countries to favor, or to drop on-site jobs from. Any case; UK, USA, UAE, Holland, Czech Republic and Korea also work. An unrecognised name prints a WARNING during a run; Setup checks names for you |
| `country_bonus` | {} | Extra points per country, e.g. `{portugal: 8}` |
| `remote_bonus` | 0 | Extra points for fully remote jobs; not added on top of a country bonus |
| `min_salary_usd` | 0 | Salary floor; 0 = ignore |
| `weights.title` / `.keywords` / `.seniority` / `.location` / `.semantic` | 35 / 30 / 10 / 15 / 10 | How much each part counts. Relative; needn't add to 100 |
| `use_embeddings` | false | Optional local meaning-based matching. Needs `sentence-transformers` (about 500 MB) |
| `profile_text` | | A short summary of you, used only with embeddings |
| `workday_search_terms` | | Searches run on each Workday and Oracle Cloud HCM site |
| `it_audit_contributor` | false | Audit titles are dropped unless this is true; then IT/cyber audit roles below manager level are kept |

## How a score is worked out

Each job gets four part-scores from 0 to 1: **title** (closeness to your titles, partial credit for title words),
**keywords** (weighted skills found, capped at `keyword_saturation`), **seniority** (preferred, acceptable or stretch level
words) and **location** (remote, places, countries). They are combined with your `weights` into 0–100. Then:

- a title containing a *rule out* word is capped at 10;
- each *costs points* phrase takes 10 off;
- a stated salary below your floor takes points off;
- country and remote bonuses are added;
- the result is kept between 0 and 100.

The **Why Scored** column shows the part-scores and the skills found. Scoring runs entirely on your computer and gives
the same result every time.

## jobs.xlsx columns

Score, Status, Company, Title, Region, Country, City, Remote, Flags, Link, Posted, First Seen, Applied Date, Follow-up,
Contact, Notes, Job ID, then hidden: Location (raw), Why Scored, AI Note. The tracking columns (Status, Applied Date, Follow-up, Contact, Notes)
are matched to jobs by **Job ID**, so don't change that column. A copy of jobs.xlsx goes to `backups/` before each rewrite.

## jobhunt.db

A SQLite database you can open with any SQLite tool (read-only is safest).

| Table | Holds |
|---|---|
| `jobs` | One row per job: where it came from, title, location, description, score and flags, open or closed, and your tracking fields |
| `sites` | One row per site: platform found, last checked, last result, failures in a row, last error |
| `runs` | One row per run: start, finish, sites checked and failed, jobs listed, new and closed |
| `skipped` | Jobs whose titles clearly don't fit, so their details aren't downloaded again for a while |

## The daily run

- **Windows:** a Task Scheduler task named **DarcaneCareers**, for your user only. It runs daily at your time, catches up after
  sleep or shutdown, runs on battery, and waits for a network. It starts `run_darcane.cmd`, which logs to `logs/scheduled.log`.
- **macOS and Linux:** one line in your crontab ending `# darcane-careers`, starting `run_darcane.sh`.

Change it in Setup or with `darcane schedule`. Uninstalling removes it.

# Getting help

- **Questions and ideas:** the project's **Discussions** tab on GitHub.
- **Something broken:** open an **issue** on GitHub. The form asks for what's needed.
- **Security problems:** report them privately; see `SECURITY.md` on GitHub.

Support is given in spare time, through GitHub only. DArcane Careers is provided under the GNU GPL v3, **without any warranty**.
