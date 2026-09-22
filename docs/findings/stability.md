# Historical playing-time stability findings

The tested lower-volatility reliability filters were **not adopted**. Among 9,285 later-block predictions with ten prior eligible appearances, both filters increased absolute point error and reduced coverage. The full-precision groups, all nine prior-minutes/volatility cells, every month and intervals are in [stability_metrics.json](stability_metrics.json).

| Selection | Retained coverage | Base MAE | Baseline MAE | Base error change versus full |
| --- | ---: | ---: | ---: | ---: |
| Full ten-history sample | 100% | 4.707526 | 4.733915 | — |
| SD ≤ development p50 | 47.3667% | 4.841817 | 4.831287 | +2.8527% |
| SD ≤ development p75 | 72.6440% | 4.796524 | 4.803588 | +1.8906% |

Coverage lost is 52.6333% and 27.3560%, respectively. Baseline MAE increases by 2.0569% and 1.4718%. These are subset-composition changes, not improvements to either underlying model. The stability analysis excludes 278 of the original 9,563 later predictions and 3,095 of 14,893 earlier predictions for insufficient ten-game history, retaining explicit flags for those original rows.

Later high-volatility group base MAE is 4.538026 versus 4.876146 in the low-volatility group: high-minus-low is −0.338120 points (−6.9342%). However, those groups average 8.931 versus 13.394 actual points. Within the lowest prior-average-minutes group, the direction reverses: base MAE is 3.357542 for low volatility versus 3.963720 for high volatility. Other role groups are mixed/non-monotonic. This is not a causal argument or a recommendation to prefer volatile players.

95% fixed-membership date-bootstrap intervals for base full-minus-retained MAE are [−0.230805, −0.038829] points for p50 and [−0.135443, −0.041537] for p75; negative means retained error is worse. The earlier block also worsens under both rules. Monthly results include April's exception: both rules improve error for both methods during April 1–10, without reversing the aggregate result.

Boundaries were calculated only from development data and frozen before later-block scoring. No additional cutoffs were searched. This is exploratory analysis of previously examined data, conditional on recorded positive-minute appearances. It does not establish a calibrated confidence score or future-period performance. See [methods](../methods.md) for boundaries and bootstrap limitations, and [reproduction](../reproduction.md) for the local-data command.
