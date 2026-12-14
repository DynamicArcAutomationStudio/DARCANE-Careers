# Security

## Reporting a problem

Please **don't** open a public issue for a security problem. Report it privately through
**Security → Report a vulnerability** on this repository
([direct link](https://github.com/DynamicArcAutomationStudio/DArcane-Careers/security/advisories/new)).
You should get a first reply within 7 days. This is a spare-time project, so fixes can take longer.

## Supported versions

Only the newest release gets fixes. Updating is the same as installing: run the installer again.

## How DArcane Careers is built to be safe

- **Your data stays on your computer.** Your profile, sites list, database and tracker live in your own
  DarcaneCareers folder. DArcane Careers sends nothing about you anywhere and has no tracking or telemetry.
- **What it connects to:** the career sites in your list; GitHub, when you install or update;
  PyPI, for libraries during install; and Playwright's download servers, only if you install the browser engine.
- **No passwords, no AI services.** DArcane Careers never asks for or stores a password, and sends nothing to
  any AI service.
- **No administrator rights.** All installers install for the current user only.
- **Checked automatically:** every change runs the tests and GitHub code scanning (CodeQL).
  Dependabot proposes library updates and security fixes. Every pull request is reviewed before merging.
- **Verifiable downloads:** each release lists SHA-256 checksums in `SHA256SUMS.txt`.

## Known limitation

The Windows installer is not code-signed, so Windows SmartScreen warns about an unknown publisher.
Download it only from this repository's Releases page, and check its checksum if you want to be sure.
