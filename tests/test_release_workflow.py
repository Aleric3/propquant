import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import pandas as pd
from pandas.testing import assert_frame_equal
from propquant.cli import check_config
from propquant.demo import synthetic_games,demo_config


class ReleaseWorkflowTests(unittest.TestCase):
    def test_installed_cli_demo_from_unrelated_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);out=root/'demo'
            env=dict(os.environ);env.pop('PYTHONPATH',None)
            result=subprocess.run([sys.executable,'-m','propquant','demo','--out-dir',str(out)],
                                  cwd=root,env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            meta=json.loads((out/'projections/projections.csv.metadata.json').read_text())
            self.assertEqual(meta['quality']['eligible_player_games'],122)
            self.assertEqual(meta['quality']['usable_projections'],4)
            self.assertEqual(meta['quality']['insufficient_history'],1)
            self.assertEqual(meta['quality']['unexpected_unusable'],0)
            self.assertFalse(Path(meta['input']['path']).is_absolute())
            evaluation=json.loads((out/'evaluation/metrics.json').read_text())
            self.assertEqual(evaluation['dataset_kind'],'synthetic')
            self.assertEqual(evaluation['blocks']['evaluation']['paired_predictions'],60)
            self.assertTrue((out/'evaluation/stability_assignments.csv').is_file())
            checked=subprocess.run([sys.executable,'-m','propquant','check','--projection',str(out/'projections/projections.csv'),
                                    '--as-of','2025-01-31'],cwd=root,env=env,capture_output=True,text=True)
            self.assertEqual(checked.returncode,0,checked.stderr)
            stale=subprocess.run([sys.executable,'-m','propquant','check','--projection',str(out/'projections/projections.csv'),
                                  '--as-of','2025-02-02'],cwd=root,env=env,capture_output=True,text=True)
            self.assertNotEqual(stale.returncode,0)
            self.assertIn('Stale',stale.stderr)

    def test_fixture_matches_generator_and_is_explicitly_synthetic(self):
        root=Path(__file__).resolve().parents[1]
        saved=pd.read_csv(root/'examples/synthetic_games.csv',dtype={'GAME_ID':str})
        assert_frame_equal(saved,synthetic_games())
        self.assertTrue(saved.PLAYER_NAME.str.startswith('Synthetic ').all())
        self.assertEqual(json.loads((root/'examples/demo_config.json').read_text()),demo_config())

    def test_config_rejects_overlapping_blocks_and_wrong_input(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'data.csv';path.write_text('fictional')
            config=demo_config();config['development_end']='2025-01-16'
            with self.assertRaisesRegex(ValueError,'overlap'):check_config(config,path)
            config=demo_config();config['input_sha256']='0'*64
            with self.assertRaisesRegex(ValueError,'hash'):check_config(config,path)


if __name__=='__main__':
    unittest.main()
