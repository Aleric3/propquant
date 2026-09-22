import unittest
import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal
from propquant.model import historical_features, next_game_projections

FEATURES = ['MIN_L10', 'MIN_L3', 'MIN_STD_L10', 'PPM_EWMA10', 'MU_GAME', 'RESID', 'SIGMA_L20']


def games():
    rows = []
    for player in [1, 2]:
        for i in range(30):
            rows.append(dict(PLAYER_ID=player, PLAYER_NAME=f'Player {player}', TEAM_ID=player,
                             GAME_ID=f'{i:03}', GAME_DATE=pd.Timestamp('2025-01-01') + pd.Timedelta(days=i),
                             MATCHUP='A vs B', MIN=10 + player * 5 + i % 9,
                             PTS=player * 8 + i % 13))
    return pd.DataFrame(rows)


class FeatureTests(unittest.TestCase):
    def test_player_isolation_and_warmup(self):
        raw = games()
        combined = historical_features(raw)
        for player in [1, 2]:
            alone = historical_features(raw[raw.PLAYER_ID == player])
            assert_frame_equal(combined.loc[combined.PLAYER_ID == player, FEATURES].reset_index(drop=True), alone[FEATURES])
            self.assertTrue(alone.loc[:2, 'MIN_L10'].isna().all())
            self.assertTrue(alone.loc[:2, 'PPM_EWMA10'].isna().all())
            self.assertTrue(alone.loc[:10, 'SIGMA_L20'].isna().all())
            self.assertTrue(pd.notna(alone.loc[11, 'SIGMA_L20']))

    def test_input_order_and_game_id_tiebreak(self):
        raw = games()
        raw.loc[1, 'GAME_DATE'] = raw.loc[0, 'GAME_DATE']
        assert_frame_equal(historical_features(raw), historical_features(raw.sample(frac=1, random_state=7)))

    def test_current_and_future_outcomes_do_not_change_pregame_features(self):
        raw = games()
        before = historical_features(raw)
        changed = raw.copy()
        changed.loc[(changed.PLAYER_ID == 1) & (changed.GAME_ID >= '015'), ['MIN', 'PTS']] = [100, 200]
        after = historical_features(changed)
        cols = [c for c in FEATURES if c != 'RESID']
        mask = (before.PLAYER_ID == 1) & (before.GAME_ID <= '015')
        assert_frame_equal(before.loc[mask, cols], after.loc[mask, cols])

    def test_next_game_matches_pregame_of_appended_game(self):
        raw = games()
        hist = historical_features(raw)
        forecasts, _ = next_game_projections(hist)
        future = raw.groupby('PLAYER_ID').tail(1).copy()
        future['GAME_DATE'] += pd.Timedelta(days=1)
        future['GAME_ID'] = '030'
        future['MIN'] = 999
        future['PTS'] = 999
        expected = historical_features(pd.concat([raw, future])).groupby('PLAYER_ID').tail(1)
        cols = ['MIN_L10', 'MIN_L3', 'MIN_STD_L10', 'PPM_EWMA10']
        np.testing.assert_allclose(forecasts[cols], expected[cols])
        sigma = np.sqrt(expected.SIGMA_L20.to_numpy()**2 +
                        (expected.PPM_EWMA10.to_numpy() * expected.MIN_STD_L10.to_numpy())**2)
        sigma = np.clip(np.clip(sigma, 3, 12) * forecasts.SIGMA_MULT.to_numpy(), 2.5, 25)
        np.testing.assert_allclose(forecasts.SIGMA, sigma)
        self.assertEqual(forecasts.GAMES_PLAYED.tolist(), [30, 30])
        self.assertEqual(forecasts.GAME_DATE.tolist(), [pd.Timestamp('2025-01-30')] * 2)
        altered = raw.copy()
        altered.loc[altered.GAME_ID == '029', 'MIN'] += 20
        updated, _ = next_game_projections(historical_features(altered))
        self.assertTrue((updated.MIN_L3 != forecasts.MIN_L3).all())

    def test_manual_windows_and_ewma(self):
        raw = games().query('PLAYER_ID == 1')
        hist = historical_features(raw)
        self.assertAlmostEqual(hist.loc[12, 'MIN_L10'], raw.MIN.iloc[2:12].mean())
        self.assertAlmostEqual(hist.loc[12, 'MIN_STD_L10'], raw.MIN.iloc[2:12].std())
        ppm = (raw.PTS / raw.MIN).iloc[:12].tolist()
        expected = ppm[0]
        for value in ppm[1:]:
            expected = (2 / 11) * value + (9 / 11) * expected
        self.assertAlmostEqual(hist.loc[12, 'PPM_EWMA10'], expected)


if __name__ == '__main__':
    unittest.main()
