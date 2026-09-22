import unittest
import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal
from propquant.performance import measures, bootstrap_dates


class PerformanceAnalysisTests(unittest.TestCase):
    def test_metrics_tolerance_ties_and_sign(self):
        rows=pd.DataFrame(dict(GAME_DATE=['2020-01-01']*4,PTS=[10.]*4,
                               BASE_MU=[13.,5.,10.,12.],BASELINE_PTS_L10=[14.,6.,10.,11.]))
        m=measures(rows)
        self.assertEqual(m['wins']['count'],1)
        self.assertEqual(m['ties']['count'],1)
        self.assertEqual(m['losses']['count'],2)
        self.assertEqual(m['methods']['model']['within_3_percent'],75.)
        self.assertEqual(m['methods']['model']['within_5_percent'],100.)
        self.assertEqual(m['methods']['model']['mean_signed_error'],0.)
        self.assertEqual(m['methods']['model']['median_absolute_error'],2.5)
        self.assertAlmostEqual(m['mae_reduction']['percent'],100*(2.25-2.5)/2.25)

    def test_cluster_bootstrap_matches_literal_resampled_rows(self):
        rows=pd.DataFrame(dict(GAME_DATE=['2020-01-01']+['2020-01-02']*3,
                               PTS=[0.]*4,BASE_MU=[1.,2.,3.,4.],BASELINE_PTS_L10=[2.,4.,5.,6.]))
        actual=bootstrap_dates(rows,draws=20,seed=19)
        selected=np.random.default_rng(19).integers(0,2,size=(20,2))
        dates=sorted(rows.GAME_DATE.unique())
        for i,draw in enumerate(selected):
            literal=pd.concat([rows.loc[rows.GAME_DATE==dates[j]] for j in draw])
            measured=measures(literal)
            self.assertAlmostEqual(actual.iloc[i].mae_absolute_reduction,measured['mae_reduction']['absolute_points'])
            self.assertAlmostEqual(actual.iloc[i].mae_relative_reduction_percent,measured['mae_reduction']['percent'])
        assert_frame_equal(actual,bootstrap_dates(rows.sample(frac=1,random_state=3),draws=20,seed=19))

    def test_identical_predictions_have_zero_bootstrap_difference(self):
        rows=pd.DataFrame(dict(GAME_DATE=['2020-01-01','2020-01-02'],PTS=[3.,5.],
                               BASE_MU=[4.,7.],BASELINE_PTS_L10=[4.,7.]))
        self.assertTrue((bootstrap_dates(rows,draws=30)==0).all().all())






if __name__=='__main__':
    unittest.main()
