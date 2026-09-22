"""Development-defined stability groups; diagnostic filters, not adopted strategy."""
import numpy as np
import pandas as pd
from propquant import model
from propquant.evaluation import metrics
from propquant.performance import SEED, DRAWS
METHODS = {'model':'BASE_MU','baseline':'BASELINE_PTS_L10'}
GROUPS = ['low','medium','high']

def add_features(raw, paired):
    hist=model.historical_features(raw)
    if hist.duplicated(['PLAYER_ID','GAME_ID']).any() or hist.duplicated(['PLAYER_ID','GAME_DATE']).any():
        raise ValueError('Ambiguous player-game/date keys')
    hist['FEATURE_PRIOR_GAMES']=hist.GAMES_PLAYED-1
    hist['PRIOR_MIN_SD_10']=hist.MIN_STD_L10.where(hist.FEATURE_PRIOR_GAMES>=10)
    hist['PRIOR_MIN_MEAN_10']=hist.MIN_L10.where(hist.FEATURE_PRIOR_GAMES>=10)
    rows=paired.merge(hist[['PLAYER_ID','GAME_ID','PRIOR_MIN_SD_10','PRIOR_MIN_MEAN_10','FEATURE_PRIOR_GAMES']],
                      on=['PLAYER_ID','GAME_ID'],how='left',validate='one_to_one')
    if not (rows.PRIOR_GAMES==rows.FEATURE_PRIOR_GAMES).all():
        raise ValueError('Historical features and saved sample history disagree')
    rows['STABILITY_ELIGIBLE']=rows.PRIOR_GAMES>=10
    if not np.isfinite(rows.loc[rows.STABILITY_ELIGIBLE,['PRIOR_MIN_SD_10','PRIOR_MIN_MEAN_10']]).all().all():
        raise ValueError('Unexpected nonfinite ten-game feature')
    return rows

def development_cutoffs(rows):
    dev=rows.loc[(rows.SPLIT=='development') & rows.STABILITY_ELIGIBLE]
    if dev.empty: raise ValueError('No eligible development rows')
    return dict(development_n=len(dev),
        volatility_tertiles=[float(v) for v in dev.PRIOR_MIN_SD_10.quantile([1/3,2/3],interpolation='linear')],
        prior_mean_minutes_tertiles=[float(v) for v in dev.PRIOR_MIN_MEAN_10.quantile([1/3,2/3],interpolation='linear')],
        reliability={label:float(dev.PRIOR_MIN_SD_10.quantile(q,interpolation='linear')) for label,q in [('p50',.5),('p75',.75)]})

def assignments(rows, cutoffs):
    rows=rows.copy()
    for feature,col,bounds in [('PRIOR_MIN_SD_10','VOLATILITY_GROUP',cutoffs['volatility_tertiles']),
                               ('PRIOR_MIN_MEAN_10','PRIOR_MINUTES_GROUP',cutoffs['prior_mean_minutes_tertiles'])]:
        rows[col]=np.select([~rows.STABILITY_ELIGIBLE,rows[feature]<=bounds[0],rows[feature]<=bounds[1]],
                            ['insufficient_history','low','medium'],default='high')
    for label,value in cutoffs['reliability'].items():
        rows['RETAIN_'+label]=rows.STABILITY_ELIGIBLE & (rows.PRIOR_MIN_SD_10<=value)
    rows['STABILITY_EXCLUSION']=np.where(rows.STABILITY_ELIGIBLE,'','fewer_than_10_prior_appearances')
    return rows

def describe(rows):
    return dict(n=len(rows),mean_actual_points=float(rows.PTS.mean()) if len(rows) else None,
                methods={name:metrics(rows,col) for name,col in METHODS.items()})

def difference(a,b):
    if a is None or b is None: return dict(points=None,percent=None)
    return dict(points=a-b,percent=100*(a-b)/b if b else None)

def block_results(rows):
    eligible=rows.loc[rows.STABILITY_ELIGIBLE]
    result=dict(original_matched_n=len(rows),eligible_n=len(eligible),
                excluded_insufficient_history=len(rows)-len(eligible),full_eligible=describe(eligible),
                volatility={g:describe(eligible.loc[eligible.VOLATILITY_GROUP==g]) for g in GROUPS})
    result['high_minus_low']={name:difference(result['volatility']['high']['methods'][name]['mae'],
                                            result['volatility']['low']['methods'][name]['mae']) for name in METHODS}
    result['by_prior_minutes']={g:{v:describe(eligible.loc[(eligible.PRIOR_MINUTES_GROUP==g) & (eligible.VOLATILITY_GROUP==v)])
                                 for v in GROUPS} for g in GROUPS}
    result['reliability']={}
    for label in ['p50','p75']:
        retained=eligible.loc[eligible['RETAIN_'+label]]
        stats=describe(retained)
        stats.update(coverage_percent=100*len(retained)/len(eligible) if len(eligible) else None,
                     coverage_denominator=len(eligible),lost_n=len(eligible)-len(retained),
                     coverage_lost_percent=100*(len(eligible)-len(retained))/len(eligible) if len(eligible) else None)
        stats['full_minus_retained']={name:dict(points=result['full_eligible']['methods'][name]['mae']-stats['methods'][name]['mae'],
            percent=100*(result['full_eligible']['methods'][name]['mae']-stats['methods'][name]['mae'])/result['full_eligible']['methods'][name]['mae'])
            if len(retained) else dict(points=None,percent=None) for name in METHODS}
        stats['baseline_minus_model']=difference(stats['methods']['baseline']['mae'],stats['methods']['model']['mae'])
        # For this contrast percentage is relative to baseline, not model.
        if len(retained): stats['baseline_minus_model']['percent']=100*stats['baseline_minus_model']['points']/stats['methods']['baseline']['mae']
        result['reliability'][label]=stats
    return result

def bootstrap_contrasts(rows, draws=DRAWS, seed=SEED):
    """Shared whole-date draws for disjoint groups and overlapping retained/full sets."""
    rows=rows.loc[rows.STABILITY_ELIGIBLE].copy()
    dates=sorted(rows.GAME_DATE.unique())
    selected=np.random.default_rng(seed).integers(0,len(dates),size=(draws,len(dates)))
    masks={'full':np.ones(len(rows),dtype=bool),'low':rows.VOLATILITY_GROUP=='low','high':rows.VOLATILITY_GROUP=='high',
           'p50':rows.RETAIN_p50,'p75':rows.RETAIN_p75}
    output={}
    for method,col in METHODS.items():
        estimates={}
        for group,mask in masks.items():
            part=rows.loc[mask]
            work=pd.DataFrame({'date':part.GAME_DATE,'error':(part[col]-part.PTS).abs()})
            grouped=work.groupby('date').error.agg(['sum','count']).reindex(dates,fill_value=0)
            totals=grouped['sum'].to_numpy()[selected].sum(axis=1)
            counts=grouped['count'].to_numpy()[selected].sum(axis=1)
            estimates[group]=np.divide(totals,counts,out=np.full(draws,np.nan),where=counts>0)
        for contrast,a,b,denom in [('high_minus_low','high','low','low'),
                                 ('full_minus_p50','full','p50','full'),('full_minus_p75','full','p75','full')]:
            delta=estimates[a]-estimates[b]
            output[f'{method}_{contrast}_points']=delta
            output[f'{method}_{contrast}_percent']=np.divide(100*delta,estimates[denom],
                out=np.full(draws,np.nan),where=estimates[denom]>0)
    frame=pd.DataFrame(output)
    intervals={c:dict(valid_draws=int(frame[c].notna().sum()),
                     interval_95=[float(v) for v in frame[c].dropna().quantile([.025,.975])] if frame[c].notna().any() else [None,None]) for c in frame}
    return frame,intervals
