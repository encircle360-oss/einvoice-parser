# Security

## Supported versions

Security fixes are made on the branch `main` and the newest release. Older versions are not maintained. einvoice-parser is in development and has no release yet.

## Reporting a vulnerability

Please do **not** open a public issue. Report it through GitHub's private reporting: ["Report a vulnerability"](https://github.com/encircle360-oss/einvoice-parser/security/advisories/new) under *Security*. Only you and the maintainers of the repository see the report. Without a GitHub account, send a description to **oss@encircle360.com**.

Helpful are: the affected version, an invented document that shows the problem, the possible impact and, if you have one, a proposal for a fix. Please send no real invoices, credentials or business data.

We confirm the receipt as soon as possible, usually within a few working days, and agree the publication of a fix with you.

## What the project holds to

- The input is untrusted. The library never raises on it, refuses a DOCTYPE before anything is declared, expands no entity, fetches nothing from the network and opens no file; every limit (size, depth, embedded files) has a test.
- No secrets and no personal data in code, tests or fixtures.
- Development tools and actions are pinned exactly; Dependabot, a secret scan (gitleaks), a dependency audit (pip-audit), a workflow audit (zizmor) and CodeQL run in the CI.

Vulnerabilities in pypdf, cryptography or Python itself please report directly to the respective project.
