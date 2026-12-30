# Notes for coding agents

Coding agents may work on this project, for maintainers and contributors alike. The person who opens a pull request remains responsible for it and must understand the change. This file is the entry point; the rules are in [CONTRIBUTING.md](CONTRIBUTING.md) and apply to people and agents alike.

## What an agent needs to know

- **Project:** a plain Python library, Python 3.14, tabs, `ruff`, `mypy --strict`. It reads e-invoices from bytes into exact data and depends on no framework and on no app; the apps of ERP-Germany depend on it, never the other way round.
- **Structure:** the package is `einvoice_parser/`; the tests are in `tests/`, with the invented documents they read in `tests/samples/`. How the parts fit together is described in [docs/en/interface.md](docs/en/interface.md).
- **Tests:** `pytest --cov` covers the package to 100 % line and branch coverage. No test reaches the network, the file system outside the repository or the real date.
- **Languages:** code, comments, commit messages and pull requests are English. The documentation is English with a German mirror; `tests/test_docs.py` fails when they drift apart.
- **Commits:** English, imperative, lower case, without prefixes and without trailers, completing "If applied, this commit will …".

## Guard rails

1. **Test first, visible in the history.** First the failing test, then the change that makes it pass. No test is weakened, skipped or deleted to get green. Coverage stays at 100 %.
2. **Never raise on input.** Whatever bytes come in, the answer is a reading or a refusal with a reason code of `Reason`.
3. **Nothing from outside.** No network, no file system, no DOCTYPE, no entity expansion.
4. **Money is exact.** Amounts and quantities are `Decimal`, never `float`, and are never rounded.
5. **Reason codes are stable.** A reason, finding, syntax or profile value, once published, keeps its spelling and meaning.
6. **The model is the contract.** The library knows no consumer and no app; a consumer shapes the neutral model into its own data in its own code. A change to the model needs a reason in the pull request and an entry in both changelogs.
7. **No real data.** No real names, companies, IBANs, amounts, identifiers or host names in code, tests or fixtures. Test data is invented; addresses use `example.com`, IBANs the invented bank code 12345678.
8. **A change of the package raises its version.** A pull request that changes `einvoice_parser/` or `pyproject.toml` raises `__version__` by one in its development counter (`0.1.0.devN`); the CI checks it (`scripts/check_version.py`). No tags and no releases: the maintainers decide those.
9. **One pull request, one topic.** Documentation in both languages and the entry in both changelogs come in the same pull request.
10. **Pinned tools.** Development tools are pinned exactly in `requirements-dev.txt`, actions by commit SHA with the version as a comment; the dependencies of the library are ranges that the pins lie inside.
11. **No mention of AI tools.** Code, documentation, commits and pull requests do not name AI tools, coding agents or assistants as authors of or contributors to a change, not even in trailers or footers.
12. **Name only what the library builds on.** Standards, public authorities and the open-source projects of this family may be named; commercial products are not. Other projects may inspire; code is written independently.
13. **The documentation describes what exists.**

## Recurring tasks

- **A new format:** a module under `einvoice_parser/formats/`, registered in `einvoice_parser/formats/__init__.py`, with invented samples and tests of its own; the README's table of formats in both languages.
