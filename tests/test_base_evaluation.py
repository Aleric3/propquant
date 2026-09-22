import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from propquant.evaluation import compare_rows, block_summary, metrics, PREDICTIONS
from propquant import model
from test_player_points_features import games

PROTOCOL = dict(development_start='2025-01-01', development_end='2025-01-15',
                evaluation_start='2025-01-16', evaluation_end='2025-01-30')


class EvaluationTests(unittest.TestCase):
    def test_input_order_and_paired_sample(self):
        raw = games()
        rows = compare_rows(raw, PROTOCOL)
        assert_frame_equal(rows, compare_rows(raw.sample(frac=1, random_state=14), PROTOCOL))
        paired = rows.loc[rows.PAIRED]
        self.assertEqual(len(paired), 54)
        self.assertTrue((paired.PRIOR_GAMES >= 3).all())
        self.assertTrue((paired.HISTORY_THROUGH < paired.GAME_DATE).all())
        self.assertTrue(np.isfinite(paired[PREDICTIONS]).all().all())
        summary = block_summary(rows)
        self.assertEqual(summary['metrics']['BASE_MU']['n'], summary['metrics']['BASELINE_PTS_L10']['n'])
        self.assertEqual(summary['exclusions'], {'insufficient_history': 6})

    def test_target_and_future_outcomes_do_not_change_predictions(self):
        raw = games()
        rows = compare_rows(raw, PROTOCOL)
        changed = raw.copy()
        changed.loc[changed.GAME_DATE >= '2025-01-16', ['MIN', 'PTS']] = [99, 123]
        modified = compare_rows(changed, PROTOCOL)
        cols = ['PLAYER_ID', 'GAME_ID', 'GAME_DATE', 'HISTORY_THROUGH', 'PRIOR_GAMES'] + PREDICTIONS
        mask = rows.GAME_DATE <= '2025-01-16'
        assert_frame_equal(rows.loc[mask, cols], modified.loc[mask, cols])
        self.assertTrue((rows.loc[rows.GAME_DATE == '2025-01-17', 'BASE_MU'].to_numpy() !=
                         modified.loc[modified.GAME_DATE == '2025-01-17', 'BASE_MU'].to_numpy()).all())

    def test_replay_equals_existing_builder_and_baseline_manual_prefix(self):
        raw = games()
        rows = compare_rows(raw, PROTOCOL)
        for day in ['2025-01-04', '2025-01-16', '2025-01-30']:
            prefix = raw.loc[raw.GAME_DATE < day]
            expected, _ = model.next_game_projections(model.historical_features(prefix))
            actual = rows.loc[rows.GAME_DATE == day].sort_values('PLAYER_ID')
            np.testing.assert_allclose(actual.BASE_MU, expected.sort_values('PLAYER_ID').MU)
            baseline = prefix.sort_values('GAME_DATE').groupby('PLAYER_ID').tail(10).groupby('PLAYER_ID').PTS.mean()
            np.testing.assert_allclose(actual.BASELINE_PTS_L10, baseline)

    def test_exclusions_and_split_boundary(self):
        raw = games()
        raw.loc[0, 'MIN'] = 0
        raw.loc[1, 'PTS'] = np.nan
        rows = compare_rows(raw, PROTOCOL)
        self.assertEqual(int((rows.EXCLUSION == 'nonpositive_minutes').sum()), 1)
        self.assertEqual(int((rows.EXCLUSION == 'missing_or_invalid_required_fields').sum()), 1)
        self.assertFalse(rows.loc[rows.GAME_ID.isin(['000','001']), 'PAIRED'].any())
        self.assertTrue((rows.loc[rows.GAME_DATE == '2025-01-15', 'SPLIT'] == 'development').all())
        self.assertTrue((rows.loc[rows.GAME_DATE == '2025-01-16', 'SPLIT'] == 'evaluation').all())
        self.assertEqual(len(rows), len(raw))

    def test_ambiguous_same_date_and_duplicate_keys_rejected(self):
        raw = games()
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            compare_rows(pd.concat([raw, raw.iloc[:1]]), PROTOCOL)
        raw.loc[1, 'GAME_DATE'] = raw.loc[0, 'GAME_DATE']
        with self.assertRaisesRegex(ValueError, 'same date'):
            compare_rows(raw, PROTOCOL)

    def test_one_method_missing_excludes_row_from_both_scores(self):
        original = model.next_game_projections

        def missing_one_player(history):
            forecast, sigma = original(history)
            forecast.loc[forecast.PLAYER_ID == 1, 'MU'] = np.nan
            return forecast, sigma

        with patch.object(model, 'next_game_projections', side_effect=missing_one_player):
            rows = compare_rows(games(), PROTOCOL)
        summary = block_summary(rows)
        self.assertEqual(summary['paired_predictions'], 27)
        self.assertEqual(summary['method_finite_predictions']['BASELINE_PTS_L10'], 54)
        self.assertEqual(summary['exclusions']['unexpected_nonfinite_prediction'], 27)
        for col in PREDICTIONS:
            self.assertEqual(summary['metrics'][col]['n'], 27)

    def test_metrics_sign_and_common_sample(self):
        rows = pd.DataFrame({'PTS':[10., 20.], 'BASE_MU':[12., 17.]})
        measured = metrics(rows, 'BASE_MU')
        self.assertEqual(measured['mae'], 2.5)
        self.assertEqual(measured['mean_signed_error'], -0.5)
        self.assertAlmostEqual(measured['rmse'], np.sqrt(6.5))


if __name__ == '__main__':
    unittest.main()
