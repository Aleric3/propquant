# Release verification

Verified locally on September 22, 2026 (UTC), using a newly created isolated Python 3.14 environment. Runtime dependencies: NumPy 2.4.2, pandas 3.0.0 and matplotlib 3.10.8. Installation downloaded dependencies; all projection, evaluation and test commands ran without API calls.

## Completed checks

- Installed the real package with `python -m pip install .` in a fresh virtual environment.
- `python -m unittest discover -s tests -v`: **30 tests passed**. These include invoking the installed package from an unrelated temporary working directory with `PYTHONPATH` removed.
- `python -m propquant demo --out-dir runs/demo`: passed. Deterministic fictional input produced 123 input rows, 122 eligible appearances, five projection rows, four usable projections and one legitimate history gap. The synthetic evaluation contains 60 later-block paired predictions. No empirical claim is based on those synthetic results.
- Ran the separate `project`, `check` and synthetic `evaluate` commands in [reproduction.md](reproduction.md). Valid explicit-date checks passed; stale-source rejection is covered by tests. Inspected the generated chart and readable reports.
- Ran the full historical `evaluate` command with a temporary authorized local input copy outside the release. Compared **1,921 numerical values** across saved aggregate metrics, both chronological blocks, all monthly results, stability groups, frozen cutoffs and uncertainty intervals: all matched within absolute tolerance **1e-12**. The input hash is documented in [data.md](data.md); the real input and row-level outputs are not bundled.
- Checked abstract syntax trees of **19 calculation functions** against the original corrected implementation: unchanged. [Source mapping](source_mapping.json) records copied files, hashes and packaging adaptations.

The temporary environment and run outputs are excluded from the public file set. Reproduction commands use checkout-relative paths and explicit user inputs; no command imports code from the original project. The original repository, including its uncommitted work and history, was left in place.

## Release boundary

[RELEASE_MANIFEST.json](../RELEASE_MANIFEST.json) is the explicit public inclusion list with file sizes and SHA-256 hashes. It excludes itself from hashing. The public files exclude the original repository’s Git history, virtual environments, caches, raw NBA datasets, personal historical row-level outputs, databases, operational runners or API clients.

Public text was scanned for private absolute paths, personal identifiers, email addresses, common credential literals and private-key markers without printing matched values. No matches were found. Chart metadata and the final directory inventory were inspected. This is a scoped local review, not a guarantee against every possible secret pattern. A before/after content-hash check found 713 of 714 inventoried original files unchanged. One excluded operational error log changed during preparation (`outputs/logs/launchd_snapshot_0730.err`); this release workflow did not write it or launch the associated runner. Its contents were not copied. Original source, data and historical findings were unchanged.

## GitHub verification and remaining limits

The [GitHub Actions run for the initial publication commit](https://github.com/Aleric3/propquant/actions/runs/35758520107) passed on Ubuntu with Python 3.11 and 3.14. Both jobs installed the package, passed the offline test suite and ran the synthetic demonstration. Local execution was on macOS/Python 3.14; Windows instructions have not been exercised. This CI run verifies the offline software workflow, not forecasting accuracy or live reliability.

The checks above were completed before publication. Publication preparation reran all 30 tests and the synthetic demo successfully; only documentation and behavior-preserving whitespace cleanup changed. The frozen model source hash was refreshed for that whitespace cleanup. No live integration or betting operation was performed. Exact historical reproduction requires the original user-supplied snapshot. No software license is currently granted; attribution is preserved in [LICENSING.md](../LICENSING.md).
