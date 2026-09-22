# Reproduction commands

Run these commands from a checkout after installation. Every output directory must be new; existing artifacts are never overwritten. Generated files are ignored by Git.

## Immediately runnable: deterministic synthetic demonstration

```sh
python -m propquant demo --out-dir runs/demo
```

This generates fictional inputs, next-game projections, quality/provenance metadata, a historical-style paired comparison, game-date bootstrap draws, fixed development-only stability diagnostics, a chart, and `runs/demo/report.md`. It needs no external data, credentials or network access after installation. It validates projections against the explicit fictional as-of date, not today's real data freshness.

The checked-in fixture can also be used directly:

```sh
python -m propquant project --input examples/synthetic_games.csv --out-dir runs/example-projection
python -m propquant check --projection runs/example-projection/projections.csv --as-of 2025-01-31
python -m propquant evaluate --input examples/synthetic_games.csv --config examples/demo_config.json --out-dir runs/example-evaluation
```

## Requires user-supplied historical data

```sh
python -m propquant evaluate --input data/player_gamelogs_2018_19_reg.csv --out-dir runs/historical
```

Put an authorized copy of the exact saved input described in [data.md](data.md) at that path first. This single command runs the chronological base-versus-baseline replay, predictive-performance metrics, game-date bootstrap, and stability analysis using the frozen historical settings. It verifies the file/model hashes and development cutoffs. The numerical calculation functions match the verified original implementation; packaging and entry points are portable.

Dates: development 2018-10-16–2019-01-31; evaluation 2019-02-01–2019-04-10. MAE is primary; errors equal prediction minus actual. Earlier evaluation outcomes update later histories, without refitting. The comparison is retrospective on previously explored data, not an untouched holdout. The baseline uses the previous up to ten positive-minute appearances with a three-game minimum, on the same paired sample.

## Project/check your own completed games

```sh
python -m propquant project --input data/player_games.csv --out-dir runs/projections
python -m propquant check --projection runs/projections/projections.csv --as-of YYYY-MM-DD
```

Replace the date with the intended pregame date. The default date is today in America/Los_Angeles. By default, source coverage must reach yesterday; after a verified no-game gap, `--expected-through YYYY-MM-DD` explicitly supplies the latest completed league-game date. This is an operator assertion, not an API-verified schedule. Generation time never makes old source games fresh. The validator checks hashes, schema, source dates, duplicate players/join names and required outputs, allowing legitimate early-history gaps. It does not prove full league coverage, current rosters or availability.

## Tests

```sh
python -m unittest discover -s tests -v
```

All tests use synthetic local inputs. They cover player isolation, past-only rolling/EWMA features, next-game timing, artifact drift/freshness, paired evaluation samples, clustered-bootstrap arithmetic, fixed development cutoffs and the installed demo from an unrelated working directory.

## Output contract

Projection artifacts contain `projections.csv` and a sidecar with input/code hashes, source-date range, UTC generation time, settings, dependency versions and quality accounting. Input paths are relative to the artifact directory, so keep the artifact and its source file in their recorded relative layout or rebuild after relocation.

Evaluation writes `comparison.csv`, `stability_assignments.csv`, frozen development cutoffs, bootstrap draws, `metrics.json`, `mae.png` and `report.md`. The stability filters are diagnostic outputs only; they are not applied to projections. Source-date coverage and generation timestamps are distinct. Preserve these artifacts together to reproduce or inspect a run.
