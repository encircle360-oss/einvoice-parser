## What changes?

<!-- One topic per pull request. What changes for whoever calls the library, and what internally? -->

## Checklist

- [ ] Test first: every change has a test that fails without it. No test was weakened.
- [ ] `pytest --cov` passes with 100 % line and branch coverage.
- [ ] `pre-commit run --all-files` passes (ruff, mypy strict, zizmor).
- [ ] The documentation in `docs/en/` and `docs/de/`, both READMEs and both changelogs match the code.
- [ ] A change to a view keeps the keys and values its consumer stores, or says which ones change and why.
- [ ] No real names, companies, IBANs, amounts, identifiers or host names in code, tests or fixtures.
- [ ] Amounts are `Decimal`, never `float`; nothing reaches the network or the file system.
