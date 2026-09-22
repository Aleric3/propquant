import unittest
import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal
from propquant.stability import add_features,development_cutoffs,assignments,block_results,bootstrap_contrasts
from propquant.evaluation import compare_rows
from test_player_points_features import games
from test_base_evaluation import PROTOCOL


class MinutesStabilityTests(unittest.TestCase):
    def sample(self):
        raw=games()
        paired=compare_rows(raw,PROTOCOL)
        return raw,paired.loc[paired.PAIRED].copy()

    def test_past_only_exact_ten_games_and_player_isolation(self):
        raw,paired=self.sample()
        before=add_features(raw,paired)
        row=before.loc[(before.PLAYER_ID==1)&(before.GAME_ID=='010')].iloc[0]
        self.assertAlmostEqual(row.PRIOR_MIN_SD_10,raw.loc[raw.PLAYER_ID==1,'MIN'].iloc[:10].std(ddof=1))
        self.assertTrue(before.loc[before.PRIOR_GAMES<10,'PRIOR_MIN_SD_10'].isna().all())
        changed=raw.copy()
        changed.loc[(changed.PLAYER_ID==1)&(changed.GAME_DATE>='2025-01-16'),['MIN','PTS']]=[100,300]
        changed.loc[changed.PLAYER_ID==2,['MIN','PTS']]=[200,400]
        after=add_features(changed,paired)
        mask=(before.PLAYER_ID==1)&(before.GAME_DATE<='2025-01-16')
        assert_frame_equal(before.loc[mask,['PRIOR_MIN_SD_10','PRIOR_MIN_MEAN_10']],after.loc[mask,['PRIOR_MIN_SD_10','PRIOR_MIN_MEAN_10']])

    def test_cutoffs_use_development_only_and_stay_fixed(self):
        raw,paired=self.sample()
        rows=add_features(raw,paired)
        cutoffs=development_cutoffs(rows)
        modified=rows.copy()
        modified.loc[modified.SPLIT=='evaluation',['PRIOR_MIN_SD_10','PRIOR_MIN_MEAN_10']]=1000
        self.assertEqual(cutoffs,development_cutoffs(modified))
        assigned=assignments(modified,cutoffs)
        self.assertTrue((assigned.loc[assigned.SPLIT=='evaluation','VOLATILITY_GROUP']=='high').all())
        self.assertFalse(assigned.loc[assigned.SPLIT=='evaluation','RETAIN_p75'].any())
        dev=rows.loc[(rows.SPLIT=='development')&rows.STABILITY_ELIGIBLE]
        self.assertEqual(cutoffs['reliability']['p50'],float(dev.PRIOR_MIN_SD_10.quantile(.5)))

    def test_assignments_preserve_predictions_and_matched_sample(self):
        raw,paired=self.sample()
        rows=add_features(raw,paired)
        assigned=assignments(rows,development_cutoffs(rows))
        self.assertEqual(len(assigned),54)
        self.assertEqual(int(assigned.STABILITY_ELIGIBLE.sum()),40)
        assert_frame_equal(assigned[['BASE_MU','BASELINE_PTS_L10']].reset_index(drop=True),paired[['BASE_MU','BASELINE_PTS_L10']].reset_index(drop=True))
        summary=block_results(assigned)
        for rule in ['p50','p75']:
            stats=summary['reliability'][rule]
            self.assertEqual(stats['methods']['model']['n'],stats['methods']['baseline']['n'])
            self.assertEqual(stats['coverage_denominator'],40)
            self.assertAlmostEqual(stats['coverage_percent']+stats['coverage_lost_percent'],100)

    def test_inclusive_boundaries_and_insufficient_history(self):
        rows=pd.DataFrame(dict(STABILITY_ELIGIBLE=[True,True,True,False],PRIOR_MIN_SD_10=[2.,4.,5.,np.nan],PRIOR_MIN_MEAN_10=[10.,20.,21.,np.nan]))
        assigned=assignments(rows,dict(volatility_tertiles=[2,4],prior_mean_minutes_tertiles=[10,20],reliability={'p50':2,'p75':4}))
        self.assertEqual(assigned.VOLATILITY_GROUP.tolist(),['low','medium','high','insufficient_history'])
        self.assertEqual(assigned.RETAIN_p50.tolist(),[True,False,False,False])
        self.assertEqual(assigned.RETAIN_p75.tolist(),[True,True,False,False])

    def test_shared_date_bootstrap_matches_literal_resampling(self):
        rows=pd.DataFrame(dict(GAME_DATE=['a','a','b','b','b'],STABILITY_ELIGIBLE=[True]*5,
            VOLATILITY_GROUP=['low','high','low','high','high'],RETAIN_p50=[True,False,True,False,False],
            RETAIN_p75=[True,True,True,False,False],PTS=[0.]*5,BASE_MU=[1.,4.,2.,5.,6.],BASELINE_PTS_L10=[2.,5.,3.,6.,7.]))
        draws,intervals=bootstrap_contrasts(rows,draws=20,seed=17)
        indices=np.random.default_rng(17).integers(0,2,size=(20,2))
        for i,idx in enumerate(indices):
            part=pd.concat([rows.loc[rows.GAME_DATE==['a','b'][j]] for j in idx])
            for name,col in [('model','BASE_MU'),('baseline','BASELINE_PTS_L10')]:
                self.assertAlmostEqual(draws.iloc[i][name+'_high_minus_low_points'],part.loc[part.VOLATILITY_GROUP=='high',col].mean()-part.loc[part.VOLATILITY_GROUP=='low',col].mean())
                self.assertAlmostEqual(draws.iloc[i][name+'_full_minus_p50_points'],part[col].mean()-part.loc[part.RETAIN_p50,col].mean())
        self.assertTrue(all(v['valid_draws']==20 for v in intervals.values()))
        shuffled,_=bootstrap_contrasts(rows.sample(frac=1,random_state=8),draws=20,seed=17)
        assert_frame_equal(draws,shuffled)


if __name__=='__main__':
    unittest.main()
