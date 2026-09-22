# PropQuant

**An offline NBA player-points forecasting and evaluation toolkit.**

Does a recent-minutes and scoring-rate forecast improve on a player's rolling points average? PropQuant makes that question reproducible: it builds past-only player features, produces traceable next-game projections, and compares predictions on identical chronological samples. It also tests whether playing-time stability identifies more predictable performances.

The public workflow covers local CSV inputs, corrected rolling/EWMA calculations, projection quality and provenance checks, baseline benchmarking, and stability diagnostics. It includes no live betting integration, API collector, or profitability claim.

## Workflow

```text
Completed player-game CSV
  → validate and order each player's history
  → past-only rolling minutes and scoring-rate features
  → next-game points projections + quality/provenance sidecar
  → chronological paired baseline comparison
  → game-date uncertainty estimates + stability diagnostics
```

Historical predictions use only earlier-date information. Next-game projections include the latest completed game. The baseline (minimum three prior games) and model are scored on the same rows; stability diagnostics additionally require ten prior appearances. Generation timestamps are kept separate from source-data dates.

## Install and run

Python **3.11+**. Python 3.14 was verified locally; the CI matrix also targets 3.11. Install the three runtime dependencies and the package:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
python -m propquant demo --out-dir runs/demo
python -m unittest discover -s tests -v
```

On Windows, activate with `.venv\Scripts\activate` instead. Installation requires package-index access unless dependencies are already available; every command after installation runs offline. Choose a new output directory for each run.

Open **`runs/demo/report.md`** for links to the projections, metadata and evaluation report. Expected demo quality output:

```text
Input rows: 123; eligible appearances: 122
Projection rows: 5; usable: 4
Expected insufficient-history rows: 1; unexpectedly unusable: 0
```

**This demonstration is synthetic.** Its deterministic fictional players and games test software behavior, not NBA accuracy. The checked-in fixture and generator are provided; no credentials or real NBA data are needed. See [reproduction commands](docs/reproduction.md) for individual projection/check commands and output definitions.

## Verified historical findings

These results come from a separate, saved **2018–19 NBA regular-season dataset**, attributed to **NBA.com**. The later comparison block is February 1–April 10, 2019, on 9,563 matched player-game predictions. This season had been explored previously; it is not an untouched holdout.

| Later-block measure | Frozen base projection | Previous-10-points baseline |
| --- | ---: | ---: |
| MAE, points | 4.670 | 4.692 |
| RMSE, points | 6.154 | 6.166 |
| Within ±3 points | 42.44% | 42.28% |
| Within ±5 points | 63.71% | 64.02% |

The base method's MAE reduction was **0.464%**, with a 95% game-date bootstrap interval of **−0.199% to +1.118%**. Earlier-block MAE was **1.101% worse**. These findings do not establish a dependable improvement over the baseline. Tolerance coverage is not betting win rate.

![Historical prediction tolerance coverage](docs/figures/tolerance_coverage.png)

**The tested stability filters were not adopted.** Development-defined lower-volatility cutoffs retained **47.37%** and **72.64%** of ten-history-eligible later predictions, while model MAE increased **2.85%** and **1.89%**. Baseline error also increased. Scoring volume and player roles differed across groups; the analysis is descriptive.

![Historical stability selection and prediction error](docs/figures/stability_selection.png)

Full-precision aggregate results and qualifications: [forecast findings](docs/findings/forecasting.md), [stability findings](docs/findings/stability.md), and [evaluation methods](docs/methods.md). These charts are historical findings, not outputs from the synthetic fixture.

## Reproduce the historical analysis

This command **requires a user-supplied authorized copy of the real input**; it does not work from the bundled synthetic fixture:

```sh
python -m propquant evaluate --input data/player_gamelogs_2018_19_reg.csv --out-dir runs/historical
```

The default configuration checks the original input hash and frozen model/cutoff settings. [Data documentation](docs/data.md) explains the expected schema, exact snapshot hash, distribution decision and how to supply a separately obtained dataset. [Reproduction instructions](docs/reproduction.md) distinguish immediately runnable examples from data-dependent commands.

## Engineering and evaluation scope

- Player-isolated windows and EWMA; no same-game actual minutes in historical prediction inputs.
- Explicit exclusions, minimum-history accounting, unique player-game checks, and immutable output directories.
- Input/code hashes, dependency versions, source-date ranges and generation timestamps in run artifacts.
- Paired metrics and whole-game-date bootstrap, preserving within-date dependence. Serial dependence across dates remains a limitation.
- Fixed development-only volatility thresholds; no strategy parameters tuned on evaluation outcomes.

The retrospective evaluation is conditional on recorded positive-minute appearances and does not predict participation. It does not validate context-adjusted projections, probability calibration, live operations, or betting advantage. Saved sportsbook artifacts lacked sufficient forecast/quote/outcome provenance for a defensible edge-performance claim.

The [verification record](docs/verification.md) documents local checks and evaluation reproduction. The [GitHub Actions workflow](.github/workflows/offline-tests.yml) runs offline tests and the synthetic demo. Raw NBA data, historical player-level outputs, databases, environments, credentials and operational scripts are excluded. **No software license is currently granted**; see [LICENSING.md](LICENSING.md).
