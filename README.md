<p align="center"><img src="docs/images/darcane-logo.png" alt="DArcane" width="420"></p>

# DArcane Careers

**Finds jobs on company career sites and ranks them for you, in an Excel tracker you control.**

[![tests](https://github.com/DynamicArcAutomationStudio/DArcane-Careers/actions/workflows/ci.yml/badge.svg)](https://github.com/DynamicArcAutomationStudio/DArcane-Careers/actions/workflows/ci.yml)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

DArcane Careers goes straight to the career pages of the companies you choose, instead of job boards.
It reads hundreds of sites in one run, scores every job against what you are looking for, and
writes the best matches to `jobs.xlsx`. You track your applications in the same file, and your
notes are kept every time it runs.

- **Free and private.** It runs on your own computer. No account, no AI service, no API keys, no tracking.
- **Reads the big hiring platforms directly.** Greenhouse, Lever, Ashby, Workday, SmartRecruiters,
  Workable, Recruitee, Oracle Cloud HCM, Eightfold, SAP SuccessFactors, Phenom and Radancy, plus ordinary careers pages. A built-in browser engine handles sites made entirely in JavaScript.
- **Ranks jobs your way.** Titles, level, skills, locations, countries and remote work all count.
- **No coding.** A Setup window creates your settings, step by step. Open it again any time to change them.
- **Runs itself.** Optional daily run on Windows, macOS and Linux.

> Status: early release (0.x). It works well for its author's own search. Expect rough edges, and please report them.

<!-- Screenshot: the jobs.xlsx tracker (added with the first release) -->

## Install

| Your computer | Download | How |
|---|---|---|
| **Windows 11** (10 best effort) | `DArcane-Careers-Setup-<version>.exe` from [Releases](https://github.com/DynamicArcAutomationStudio/DArcane-Careers/releases) | Double-click. If Windows says *"Windows protected your PC"*, choose **More info → Run anyway**. The installer is not code-signed. |
| **Windows company PC** that blocks installers | `darcane-careers-<version>.zip` from Releases | Unzip and double-click `installer\install.cmd`. Needs [Python 3.11+](https://www.python.org/downloads/). |
| **macOS 14+** or **Linux** (Ubuntu 22.04+, Debian 12+) | `darcane-careers-<version>.zip` from Releases | Unzip, then in Terminal: `sh installer/install.sh`. Needs Python 3.11+. |

Or install the newest version with one command:

```powershell
# Windows (PowerShell)
powershell -NoProfile -ExecutionPolicy Bypass -c "irm https://raw.githubusercontent.com/DynamicArcAutomationStudio/DArcane-Careers/main/installer/install.ps1 | iex"
```

```sh
# macOS / Linux
curl -fsSL https://raw.githubusercontent.com/DynamicArcAutomationStudio/DArcane-Careers/main/installer/install.sh | sh
```

Read a script before you pipe it into a shell. Both are short and commented.

The **[User Guide](docs/user-guide.md)** (also attached to each release as a PDF) covers installing,
setup, daily use, every file and setting, and what to do about security warnings.

## Quick start

1. **DArcane Careers Setup** asks what you are looking for, with a ready-made starting point for IT leadership or analyst roles.
2. **DArcane Careers Run now** checks every site. The first run takes a while; later runs are faster.
3. Open **jobs.xlsx** in your DarcaneCareers folder. Best matches are at the top. Fill in Status, Applied Date and Notes as you go.

Changed your mind about something? Open **DArcane Careers Setup** again and click the step you want to change.

## Commands

| Command | What it does |
|---|---|
| `darcane setup` | Open the Setup window: preferences, sites list, daily run and browser engine (`--text` for the terminal version) |
| `darcane run` | Check the career sites, score jobs, update `jobs.xlsx` (`--batch N`, `--all`, `--only TEXT`, `--group NAME`, `--today`) |
| `darcane rescore` | Re-rank the jobs you already have after changing settings. No internet needed |
| `darcane sites add <url>` | Add a career site; the platform is detected for you |
| `darcane sites check` | Find problems in your sites list |
| `darcane sites export` | Save your list as CSV, e.g. to share it |
| `darcane schedule on 07:30` / `off` | Switch the daily run on or off |

## Your files

Everything personal stays in one folder, `DarcaneCareers` in your home folder (`C:\Users\<you>\DarcaneCareers` on Windows).
Updates and uninstalling never touch it.

| File | What it is |
|---|---|
| `profile.yaml` | Your preferences (made by Setup) |
| `sites.xlsx` | The career sites to check. Edit it in Excel or through Setup |
| `jobs.xlsx` | Your tracker |
| `jobhunt.db` | The app's memory of every job it has seen |
| `logs/` | What happened on each run |

## Known limits

- **Full runs are slow:** several hours with the 307-site starter list (3 to 5 with the original 177), because Workday
  sites limit request rates and DArcane Careers waits between retries. Run it daily in the background, give sites a Day
  in sites.xlsx, or check part of the list with `darcane run --batch 40` or `--group NAME`. Sites with no matching job
  for 90 days are checked weekly.
- **English title rules:** Adecco sites in Italy, Germany, France, Spain, Belgium and the Netherlands list many jobs but few are
  kept, because their titles are in the local language. Add local-language titles in Setup if you want them.
- **Some sites need work:** `app/starter/sites-needing-work.csv` lists sites that returned no jobs in testing.
- **No dedicated reader yet** for Avature, Taleo or Beamery sites (try Type `playwright`), or for job feeds that need a sign-in token.
  iCIMS sites refused automated reads in testing, so they are left out of the starter list.

## Using it responsibly

DArcane Careers reads public career pages the way a browser does, and pauses between requests to the same site.
Keep those pauses on. Use it for your own job search, and follow each site's terms of use.

## Help and support

<img src="docs/images/help.png" alt="" width="48" align="left">

Start with the [user guide](docs/user-guide.md) and its Troubleshooting section.
<br clear="left">

- **Questions and ideas:** [Discussions](https://github.com/DynamicArcAutomationStudio/DArcane-Careers/discussions)
- **Something broken:** [open an issue](https://github.com/DynamicArcAutomationStudio/DArcane-Careers/issues/new/choose)
- **Security problem:** report it privately; see [SECURITY.md](SECURITY.md)

Support is given in spare time, through GitHub only.

## Contributing

Adding companies to the shared starter list is the easiest way to help, and needs no coding.
See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

DArcane Careers is free software: you can redistribute it and/or modify it under the terms of the
[GNU General Public License v3](LICENSE). It is distributed **without any warranty**, without even
the implied warranty of merchantability or fitness for a particular purpose.

### Logo and icon images

The DArcane logo, badge and help (wizard) images are the property of Dynamic Arc Group and are **not**
covered by the GPL. They are in `app/assets/`, `installer/images/`, `docs/images/darcane-logo.png` and
`docs/images/help.png`. Please don't use them in other projects or forks without permission. The code and
the rest of the documentation stay under the GPL v3.
