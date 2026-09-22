import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from propquant import artifacts as artifact
from propquant import model
from test_player_points_features import games


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.input = self.root / 'games.csv'
        games().to_csv(self.input, index=False)
        self.env = patch.dict('os.environ', {'NBA_PROJECTION_EXPECTED_THROUGH': ''})
        self.env.start()
        self.addCleanup(self.env.stop)

    def build(self, name='run'):
        return artifact.build(self.input, self.root / name)

    def test_repeat_build_matches_corrected_calculation(self):
        path, meta = self.build()
        second, _ = self.build('repeat')
        self.assertEqual(path.read_bytes(), second.read_bytes())
        raw = pd.read_csv(self.input, dtype={'GAME_ID': str})
        expected, _ = model.next_game_projections(model.historical_features(raw))
        actual = pd.read_csv(path, parse_dates=['GAME_DATE'])
        assert_frame_equal(actual, expected.reset_index(drop=True), check_dtype=False)
        artifact.validate(path, '2025-01-31')
        self.assertEqual(meta['input']['sha256'], artifact.sha256(self.input))
        self.assertEqual(meta['input']['source_date_max'], '2025-01-30')
        with self.assertRaises(FileExistsError):
            self.build()

    def test_new_generation_does_not_make_old_data_fresh(self):
        path, _ = self.build()
        with self.assertRaisesRegex(ValueError, 'Stale'):
            artifact.validate(path, '2025-02-02')
        # An explicit externally established cutoff can cover a no-game interval.
        artifact.validate(path, '2025-02-02', '2025-01-30')
        with self.assertRaisesRegex(ValueError, 'on/after'):
            artifact.validate(path, '2025-01-30')

    def test_missing_metadata_hash_mismatch_and_code_mismatch(self):
        with self.assertRaisesRegex(ValueError, 'missing metadata'):
            artifact.validate(self.input, '2025-01-31')
        path, meta = self.build()
        original = path.read_bytes()
        path.write_bytes(original + b'\n')
        with self.assertRaisesRegex(ValueError, 'Projection hash'):
            artifact.validate(path, '2025-01-31')
        path.write_bytes(original)
        meta['code']['source_sha256'] = {}
        artifact.sidecar(path).write_text(json.dumps(meta))
        with self.assertRaisesRegex(ValueError, 'code or configuration'):
            artifact.validate(path, '2025-01-31')

    def test_changed_input_rejected(self):
        path, _ = self.build()
        self.input.write_text(self.input.read_text() + '\n')
        with self.assertRaisesRegex(ValueError, 'Input hash'):
            artifact.validate(path, '2025-01-31')

    def test_quality_exclusions_and_expected_early_history(self):
        raw = games()
        early = raw.iloc[:1].copy()
        early['PLAYER_ID'], early['PLAYER_NAME'] = 3, 'New Player'
        invalid = raw.iloc[:2].copy()
        invalid['GAME_ID'] = ['bad1', 'bad2']
        invalid['MIN'] = [0, np.nan]
        pd.concat([raw, early, invalid]).to_csv(self.input, index=False)
        path, meta = self.build()
        q = meta['quality']
        self.assertEqual(q['eligible_player_games'], 61)
        self.assertEqual(q['exclusions'], {'missing_or_invalid_required_fields': 1, 'nonpositive_minutes': 1})
        self.assertEqual(q['insufficient_history'], 1)
        self.assertEqual(q['unexpected_unusable'], 0)
        self.assertEqual(q['usable_projections'], 2)
        artifact.validate(path, '2025-01-31')

    def test_duplicate_input_and_infinite_input_rejected(self):
        raw = games()
        pd.concat([raw, raw.iloc[:1]]).to_csv(self.input, index=False)
        with self.assertRaisesRegex(ValueError, 'Duplicate input'):
            self.build()
        raw['MIN'] = raw.MIN.astype(float)
        raw.loc[0, 'MIN'] = np.inf
        raw.to_csv(self.input, index=False)
        with self.assertRaisesRegex(ValueError, 'Infinite input'):
            self.build()

    def test_corrupt_output_semantics_rejected_even_with_updated_hash(self):
        for col, value, error in [('PLAYER_ID', 1, 'Duplicate'), ('MU', np.inf, 'unusable'),
                                  ('SIGMA', 0, 'unusable'), ('MU_CTX', 1, 'Context-adjusted')]:
            with self.subTest(column=col, value=value):
                path, meta = self.build(f'{col}_{value}')
                rows = pd.read_csv(path)
                rows.loc[1, col] = value
                rows.to_csv(path, index=False)
                meta['output']['sha256'] = artifact.sha256(path)
                artifact.sidecar(path).write_text(json.dumps(meta))
                with self.assertRaisesRegex(ValueError, error):
                    artifact.validate(path, '2025-01-31')




if __name__ == '__main__':
    unittest.main()
