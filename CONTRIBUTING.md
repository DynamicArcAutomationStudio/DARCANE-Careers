# Contributing to DArcane Careers

Thanks for helping. Every change goes through a pull request and is reviewed before it is merged.

## The easy way: add companies

The shared starter list is [`app/starter/sites.csv`](app/starter/sites.csv). New users can start from it.

- **No coding:** open an issue with the **Add a company** form.
- **With a pull request:** add a line to `sites.csv`:

  ```csv
  Company,URL,Type,Category,Notes
  Acme Bank,https://acme.wd3.myworkdayjobs.com/External,Auto,Banks,
  ```

  - `URL` must be the page that **lists** the jobs, starting with `https://`.
  - `Type` is usually `Auto`; DArcane Careers works out the platform. Use `playwright` only for sites that show jobs only after JavaScript runs.
  - `Category` becomes a tab in each user's `sites.xlsx`.
  - Already have a list in DArcane Careers? `darcane sites export my-sites.csv` writes it in this format.

The tests check the list for duplicates, bad URLs and unknown types.

**Good first task:** [`app/starter/sites-needing-work.csv`](app/starter/sites-needing-work.csv) lists companies whose
careers page returned no jobs in testing. Find the page that really lists their jobs (or the right Type), check it with
`darcane diagnose <url>`, and move the line into `sites.csv`. It includes 11 Adecco country sites with no usable job feed yet.

`app/adecco_regions.json` holds, for each Adecco country site, the job-search request that site's own page makes,
keyed by locale (for example `en-ca`). To add a country, run `darcane discover --only "Adecco - <Country>"`, which records
the requests the page makes in `discovery.json`, and copy the Adecco search request's endpoint and body into the file.

## Working on the code

You need Python 3.11 or newer and Git.

```sh
git clone https://github.com/DynamicArcAutomationStudio/DArcane-Careers.git
cd DArcane-Careers
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m unittest discover -s tests   # tests
python -m ruff check .                 # lint
```

Use a separate data folder while developing, so you don't change your real job search:

```sh
# Windows PowerShell: $env:DARCANE_HOME = "$PWD\devdata"     macOS/Linux: export DARCANE_HOME=$PWD/devdata
python app/jobhunt.py setup
```

### Where things are

| Path | What |
|---|---|
| `app/jobhunt.py` | Command line: run, rescore, setup, sites, schedule |
| `app/adapters.py` | One reader per hiring platform (Greenhouse, Workday, ...) |
| `app/scoring.py` | How a job is scored. Local and deterministic: no network, no AI |
| `app/geo.py` | Turns location text into countries, cities and regions. Add aliases and cities here |
| `app/diagnose.py`, `app/discover.py` | Explain why a site returns nothing; find which platform a careers page uses |
| `app/store.py` | The SQLite database |
| `app/xlsxio.py` | Reading `sites.xlsx`, writing `jobs.xlsx`, keeping users' tracking edits |
| `app/setup_gui.py` | DArcane Careers Setup window (Tk) |
| `app/setup_wizard.py` | Profile loading and saving, and the text version of Setup |
| `app/country_regions.json` | Which region each country is in, for the Setup window |
| `app/sitetool.py`, `app/scheduler.py`, `app/browser.py` | Sites list, daily run, browser engine |
| `app/profiles/` | The profile template and the starting points offered in Setup |
| `installer/` | Windows and macOS/Linux installers, the packaged-app recipe, the Inno Setup script |
| `docs/` | The user guide; `build_docs.py` turns it into Word and PDF |
| `tests/` | Automated tests. They never use the internet |

### Rules of the road

- **Never commit personal data:** no real profiles, trackers, databases, logs or keys. `.gitignore` blocks the usual files.
- **Be polite to sites.** Keep the per-site delays. New adapters should read the same public data a careers page loads in a browser.
- **No AI services and no accounts.** Scoring stays local and gives the same result every time.
- **Add a test** for any change in behavior. Tests must not use the internet; see `tests/test_pipeline.py` for fake site responses.
- **Keep the user guide in step** with anything users see.

## License of contributions

DArcane Careers is GPL-3.0. By opening a pull request you agree your contribution is released under the same license.
Contributors are credited in the release notes.
