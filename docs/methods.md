# Forecasting and evaluation design

## Frozen base method

For each player, sort eligible completed games by date/game ID. Historical windows are shifted inside the player group, so rolling statistics and EWMA cannot cross player boundaries. The final next-game calculation includes the latest completed game.

- Minutes projection: 0.7 × prior-three mean minutes + 0.3 × prior-ten mean minutes. The former needs two observations and the latter three; the original fallback remains unchanged.
- Points per minute: span-10 EWMA, `adjust=False`, requiring three observations, computed per player.
- Mean points: projected minutes × EWMA points per minute.
- The inherited residual/minutes-based sigma, fallbacks and clips are retained. Its calibration is not validated by the point-error benchmark.

The release's calculation functions are copied from the corrected working implementation. [Source mapping](source_mapping.json) records source hashes and adaptations; function-body equivalence was checked locally. API-pulling and operational entry points were excluded, not simulated.

## Chronological benchmark

Development/history dates: 2018-10-16–2019-01-31. Later evaluation dates: 2019-02-01–2019-04-10. The method is fixed, with no fitting/tuning on either block. Each target date is forecast from a strictly earlier-date prefix using the same next-game function. Earlier evaluation outcomes become history for later games; future outcomes do not.

Baseline: each player's mean points over the previous up to ten eligible positive-minute appearances, minimum three. Both methods use the same finite-prediction rows. Primary metric is row-weighted MAE; secondary outputs include RMSE, median absolute error, signed error (prediction minus actual), inclusive ±3/±5 coverage, and absolute-error wins/ties/losses. Ties use an absolute tolerance of 1e-12 points. None of these is a betting win rate.

Paired bootstrap: 10,000 draws, seed 20260921. Sample whole game dates with replacement separately within each block, retain all observations in each selected date, and recompute pooled row-weighted errors. Report percentile 95% intervals. This preserves within-date dependence but not serial dependence across dates, repeated-player/team effects, overlapping windows, drift, or prior experimentation.

The season appeared in earlier experiments. The later block is retrospective evaluation, not an untouched holdout. Saved logs may contain retrospective corrections, and eligibility is conditional on actual positive-minute appearances rather than a pregame roster/participation forecast.

## Stability diagnostics

Minutes SD uses the previous ten eligible appearances, all ten required, sample SD (`ddof=1`). It reuses the corrected historical feature and masks shorter histories. Prior-average-minutes role groups also use those ten appearances. No target-game minutes enter group assignment.

Development-only linear quantiles define volatility tertiles (4.453463071962457 and 5.9479221395187905 minutes SD), prior-average-minutes tertiles (19.8 and 28.6), and reliability cutoffs p50=5.125101625008682 / p75=6.477310827461931. Upper boundaries are inclusive; ties are not split. Later observations use unchanged boundaries. All nine role/volatility cells and all months are reported.

Stability bootstrap draws whole dates and preserves fixed memberships/cutoffs, pairing all methods and full/retained contrasts with identical resamples. Percent high-minus-low differences use low-group MAE; percent full-minus-retained reductions use full-eligible MAE. Cutoff-estimation uncertainty is not included. Empty-group draws are omitted per contrast with valid counts recorded.

Lower volatility was tested as a candidate selection signal, not a calibrated confidence score. Both cutoffs increased aggregate MAE while reducing coverage, so neither was adopted. Groups differ in roles/scoring volume; associations are descriptive, not causal.
