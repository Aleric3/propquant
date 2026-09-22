"""Chronological replay of the unchanged base method and previous-ten-points baseline."""
import numpy as np
import pandas as pd
from propquant import model
KEYS = ['PLAYER_ID', 'GAME_ID']
PREDICTIONS = ['BASE_MU', 'BASELINE_PTS_L10']
BUCKETS = ['<10', '10–<20', '20–<30', '30+']

def split_labels(dates, protocol):
    labels = pd.Series('outside_split', index=dates.index)
    labels.loc[dates.isna()] = 'unassigned_date'
    for split in ['development', 'evaluation']:
        labels.loc[dates.between(protocol[f'{split}_start'], protocol[f'{split}_end'])] = split
    return labels

def compare_rows(raw, protocol, progress=False):
    """Forecast each date from strictly earlier dates; outcomes enter only scoring."""
    raw = raw.copy()
    required = ['GAME_DATE', 'GAME_ID', 'PLAYER_ID', 'PLAYER_NAME', 'TEAM_ID', 'MATCHUP', 'MIN', 'PTS']
    if set(required) - set(raw):
        raise ValueError('Missing required input columns')
    raw = raw[required].copy()
    raw['GAME_DATE'] = pd.to_datetime(raw.GAME_DATE, errors='coerce')
    for col in ['MIN', 'PTS']:
        raw[col] = pd.to_numeric(raw[col], errors='coerce')
    if raw.duplicated(KEYS).any():
        raise ValueError('Duplicate player-game keys')
    if np.isinf(raw[['MIN', 'PTS']]).any().any():
        raise ValueError('Infinite MIN/PTS input')
    missing = raw[['PLAYER_ID', 'PLAYER_NAME', 'GAME_ID', 'GAME_DATE', 'MIN', 'PTS']].isna().any(axis=1)
    raw['EXCLUSION'] = 'eligible'
    raw.loc[missing, 'EXCLUSION'] = 'missing_or_invalid_required_fields'
    raw.loc[~missing & (raw.MIN <= 0), 'EXCLUSION'] = 'nonpositive_minutes'
    eligible = raw.loc[raw.EXCLUSION == 'eligible'].copy()
    if eligible.duplicated(['PLAYER_ID', 'GAME_DATE']).any():
        raise ValueError('Multiple appearances for a player on the same date; ordering is ambiguous')
    # historical_features is causal and grouped per player. Only earlier-date rows
    # are handed to the existing next-game builder, including for pooled sigma.
    hist = model.historical_features(eligible)
    dates = sorted(hist.GAME_DATE.unique())
    batches = []
    for index, day in enumerate(dates):
        targets = hist.loc[hist.GAME_DATE == day, KEYS + ['GAME_DATE']].copy()
        prefix = hist.loc[hist.GAME_DATE < day]
        if prefix.empty:
            for col in ['BASE_MU', 'BASELINE_PTS_L10', 'PRIOR_GAMES', 'PRIOR_MIN_L10', 'MIN_PROJ', 'PPM_EWMA10']:
                targets[col] = np.nan
            targets['HISTORY_THROUGH'] = pd.NaT
        else:
            forecast, _ = model.next_game_projections(prefix)
            forecast = forecast[['PLAYER_ID', 'GAME_DATE', 'GAMES_PLAYED', 'MU', 'MIN_L10', 'MIN_PROJ', 'PPM_EWMA10']].rename(
                columns={'GAME_DATE': 'HISTORY_THROUGH', 'GAMES_PLAYED': 'PRIOR_GAMES',
                         'MU': 'BASE_MU', 'MIN_L10': 'PRIOR_MIN_L10'})
            prior10 = prefix.groupby('PLAYER_ID').tail(10).groupby('PLAYER_ID').PTS.agg(['mean', 'count'])
            prior10['BASELINE_PTS_L10'] = prior10['mean'].where(prior10['count'] >= 3)
            forecast = forecast.merge(prior10[['BASELINE_PTS_L10']], on='PLAYER_ID', validate='one_to_one')
            targets = targets.merge(forecast, on='PLAYER_ID', how='left', validate='many_to_one')
        batches.append(targets)
        if progress and (index + 1) % 20 == 0:
            print(f'Forecasted {index + 1}/{len(dates)} dates (no metrics computed yet)', flush=True)
    if not batches:
        raise ValueError('No eligible target appearances')
    forecasts = pd.concat(batches, ignore_index=True).drop(columns='GAME_DATE')
    rows = raw.merge(forecasts, on=KEYS, how='left', validate='one_to_one')
    rows['PRIOR_GAMES'] = rows.PRIOR_GAMES.fillna(0).astype(int)
    active = rows.EXCLUSION == 'eligible'
    rows.loc[active & (rows.PRIOR_GAMES < 3), 'EXCLUSION'] = 'insufficient_history'
    finite = np.isfinite(rows[PREDICTIONS]).all(axis=1)
    rows.loc[(rows.EXCLUSION == 'eligible') & ~finite, 'EXCLUSION'] = 'unexpected_nonfinite_prediction'
    rows['PAIRED'] = (rows.EXCLUSION == 'eligible') & finite
    rows['SPLIT'] = split_labels(rows.GAME_DATE, protocol)
    rows['PRIOR_MIN_BUCKET'] = pd.cut(rows.PRIOR_MIN_L10, [0, 10, 20, 30, np.inf],
                                    right=False, labels=BUCKETS)
    for name in PREDICTIONS:
        rows[name + '_ERROR'] = (rows[name] - rows.PTS).where(rows.PAIRED)
    return rows.sort_values(['GAME_DATE', 'GAME_ID', 'PLAYER_ID']).reset_index(drop=True)

def metrics(rows, column):
    if rows.empty:
        return dict(n=0, mae=None, rmse=None, mean_signed_error=None)
    error = rows[column] - rows.PTS
    return dict(n=len(rows), mae=float(error.abs().mean()), rmse=float(np.sqrt((error**2).mean())),
                mean_signed_error=float(error.mean()))

def block_summary(rows):
    paired = rows.loc[rows.PAIRED]
    result = dict(raw_player_games=len(rows), eligible_appearances=int(rows.EXCLUSION.isin(
        ['eligible', 'insufficient_history', 'unexpected_nonfinite_prediction']).sum()),
        paired_predictions=len(paired), coverage_denominator=len(rows),
        dates=[str(paired.GAME_DATE.min().date()), str(paired.GAME_DATE.max().date())] if len(paired) else [],
        distinct_games=int(paired.GAME_ID.nunique()), players=int(paired.PLAYER_ID.nunique()),
        exclusions={str(k): int(v) for k,v in rows.loc[~rows.PAIRED, 'EXCLUSION'].value_counts().items()},
        method_finite_predictions={col:int(np.isfinite(rows[col]).sum()) for col in PREDICTIONS},
        metrics={col:metrics(paired,col) for col in PREDICTIONS})
    result['mae_base_minus_baseline'] = (result['metrics']['BASE_MU']['mae'] - result['metrics']['BASELINE_PTS_L10']['mae']) if len(paired) else None
    result['prior_minutes_breakdown'] = {bucket:dict(n=int((paired.PRIOR_MIN_BUCKET == bucket).sum()),
        metrics={col:metrics(paired.loc[paired.PRIOR_MIN_BUCKET == bucket],col) for col in PREDICTIONS}) for bucket in BUCKETS}
    return result
