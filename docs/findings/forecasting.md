# Historical point-forecast findings

Source: saved NBA.com 2018–19 regular-season game logs, reviewed as a previously explored retrospective dataset. Full precision is in [baseline_metrics.json](baseline_metrics.json) and [performance_metrics.json](performance_metrics.json). No raw player-game data is included in this release.

| Later evaluation: 2019-02-01–2019-04-10 | Base | Baseline |
| --- | ---: | ---: |
| MAE | 4.670052496 | 4.691814019 |
| RMSE | 6.153992775 | 6.166329606 |
| Median absolute error | 3.629538588 | 3.700000000 |
| Signed error | −0.340279752 | −0.254181958 |
| Within ±3 | 42.4448% | 42.2775% |
| Within ±5 | 63.7143% | 64.0176% |

All percentages use the same 9,563 paired rows. MAE reduction is 0.021761523 points (0.463819%); RMSE reduction is 0.012336831 (0.200068%). Percentage reduction is 100 × (baseline error − model error) / baseline error. Positive favors the model.

Base predictions are closer on 50.9045%, tied on 0.0418%, and worse on 49.0536%. This compares absolute prediction errors, not betting outcomes. Tolerance coverage asks how often error lies within a fixed band, while average error reduction accounts for the magnitude of misses. These measures can disagree.

The later-block 95% game-date bootstrap interval for model-minus-baseline MAE is [−0.052543, +0.009253] points; relative MAE reduction is [−0.198832%, +1.117754%]. The earlier block favors the baseline: base/baseline MAE 4.585309/4.535389, a −1.100681% reduction. The corresponding relative-reduction interval is [−1.630811%, −0.564472%]. Bootstrap assumptions and remaining dependence are documented in [methods](../methods.md).

| Scored month | Relative MAE reduction |
| --- | ---: |
| October 2018, from Oct 22 | −4.1984% |
| November 2018 | −1.4299% |
| December 2018 | −0.5434% |
| January 2019 | −0.4609% |
| February 2019 | +1.2221% |
| March 2019 | −0.0610% |
| April 2019, through Apr 10 | +0.3997% |

Coverage is explicit: later raw records 9,708, nonpositive-minute exclusions 30, insufficient-history exclusions 115, scored predictions 9,563. Earlier raw records 16,393, corresponding exclusions 60 and 1,440, scored predictions 14,893. The original model/baseline settings and matched sample were not tuned for these results.

The evidence supports near-baseline performance with mixed chronological results, not a dependable accuracy advantage. Saved sportsbook quotes/forecasts/outcomes did not establish sufficient pregame lineage and identity matching for calibration, Brier-score or realized-edge evaluation. Projection-minus-line (points), probability-minus-market (percentage points), expected net return and realized settlement are different quantities; a model-generated expected edge is not evidence of a real advantage. Live/context-adjusted pipelines and profitability are outside the verified project scope.
