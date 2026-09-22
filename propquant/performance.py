"""Paired prediction metrics and whole-game-date bootstrap."""
import numpy as np
import pandas as pd
SEED, DRAWS = 20260921, 10000
TIE_ATOL = 1e-12

def measures(rows):
    errors = {name: rows[col].to_numpy(float) - rows.PTS.to_numpy(float)
              for name,col in [('model','BASE_MU'),('baseline','BASELINE_PTS_L10')]}
    result = {'n':len(rows), 'dates':int(rows.GAME_DATE.nunique()), 'methods':{}}
    for name,e in errors.items():
        a = np.abs(e)
        result['methods'][name] = dict(mae=float(a.mean()), rmse=float(np.sqrt(np.mean(e**2))),
            median_absolute_error=float(np.median(a)), mean_signed_error=float(e.mean()),
            within_3_count=int((a <= 3).sum()), within_3_percent=float(100*np.mean(a <= 3)),
            within_5_count=int((a <= 5).sum()), within_5_percent=float(100*np.mean(a <= 5)))
    diff = np.abs(errors['model']) - np.abs(errors['baseline'])
    tie = np.isclose(diff,0,rtol=0,atol=TIE_ATOL)
    for label, mask in [('wins',(diff < 0) & ~tie),('ties',tie),('losses',(diff > 0) & ~tie)]:
        result[label] = dict(count=int(mask.sum()), percent=float(100*mask.mean()))
    for metric in ['mae','rmse']:
        base, mdl = result['methods']['baseline'][metric], result['methods']['model'][metric]
        result[metric+'_reduction'] = dict(absolute_points=base-mdl, percent=100*(base-mdl)/base if base else None)
    return result

def bootstrap_dates(rows, draws=DRAWS, seed=SEED):
    work = pd.DataFrame({'date':rows.GAME_DATE.to_numpy(),
        'model':np.abs(rows.BASE_MU.to_numpy()-rows.PTS.to_numpy()),
        'baseline':np.abs(rows.BASELINE_PTS_L10.to_numpy()-rows.PTS.to_numpy())})
    grouped = work.groupby('date',sort=True).agg(model=('model','sum'),baseline=('baseline','sum'),n=('model','size'))
    rng = np.random.default_rng(seed)
    selected = rng.integers(0,len(grouped),size=(draws,len(grouped)))
    # Sufficient statistics retain every observation within each sampled date.
    denominator = grouped.n.to_numpy()[selected].sum(axis=1)
    model = grouped.model.to_numpy()[selected].sum(axis=1)/denominator
    baseline = grouped.baseline.to_numpy()[selected].sum(axis=1)/denominator
    result = pd.DataFrame({'mae_model_minus_baseline':model-baseline,
                           'mae_absolute_reduction':baseline-model,
                           'mae_relative_reduction_percent':100*(baseline-model)/baseline})
    return result
