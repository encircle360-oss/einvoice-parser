# Contributing to einvoice-parser

Issues and pull requests are welcome. einvoice-parser is a Python library that reads e-invoices into data; it is in development. This page describes how a contribution works and which rules apply. The rules apply to people and coding agents alike, see [AGENTS.md](AGENTS.md).

## Reporting problems and ideas

Please open an [issue from the templates](https://github.com/encircle360-oss/einvoice-parser/issues/new/choose). **No real invoices, names, companies, IBANs, amounts or identifiers** in issues or pull requests; an invented document is fine as long as it shows the problem. Security issues are not reported publicly but as described in [SECURITY.md](SECURITY.md).

## A pull request

1. **Branch by topic**, such as `ubl-delivery-party`.
2. **Test first.** Each change starts with a test that fails without it. No existing test is weakened or deleted to get green. Coverage stays at 100 % line and branch coverage.
3. **Raise the version** when the pull request changes the package (`einvoice_parser/` or `pyproject.toml`): `__version__` in `einvoice_parser/__init__.py` goes up by one in its development counter, `0.1.0.devN` to `0.1.0.devN+1`. The library is installed by commit, and pip keeps an installed copy whose version equals the one asked for, so every change that reaches `main` needs a version of its own. The CI job "Version raised with the package" fails otherwise; `python scripts/check_version.py origin/main` checks it locally. Releases and tags are the maintainers' decision.
4. **One topic per pull request**, with its documentation in English and German and its entry in both changelogs (`CHANGELOG.md`, `CHANGELOG.de.md`).
5. **Check locally:** `pip install -r requirements-dev.txt`, then `pytest --cov` and `pre-commit run --all-files` at the root of the repository.
6. **Open the pull request.** The template asks for the change and a checklist. The CI must be green.
7. **Review.** A maintainer reviews every change before it is merged.

## Rules in the code

- **Never raise on input**, and never reach the network or the file system.
- **Money is `Decimal`**, never `float`, and is never rounded.
- **Typed:** `mypy --strict` passes.
- **English in the code**, English and German in the documentation.
- **Comments explain why**, never what, and never the history of a change.
- **No new dependencies without a reason.** A dependency of the library is a range the apps can resolve beside Frappe; a development tool is pinned exactly; both are justified in the pull request and in the README.
- **Style:** `ruff` with the configuration in `pyproject.toml` (tabs, 110 characters, double quotes).

## Commits

Commit messages are English, in the imperative, in lower case, and complete the sentence "If applied, this commit will …": `read the delivery party of a ubl invoice`. No ticket prefixes, no trailers.

## Conduct

We treat each other with respect, take criticism of the work and not of the person, and assume that everyone does their best. Whoever does not keep to this is addressed by the maintainers and excluded if necessary.

## Licence of contributions

By contributing you agree that your contribution is published under the [AGPL-3.0-or-later](LICENSE), and you confirm that you have the right to contribute it under that licence.
