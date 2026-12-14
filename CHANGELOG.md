# Changelog

All notable changes are listed here. Versions follow [semantic versioning](https://semver.org/).

## [0.1.0] - unreleased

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
