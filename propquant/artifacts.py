"""Offline, versioned projection artifacts and fail-closed consumer validation."""
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from propquant import model

ROOT = Path(__file__).resolve().parents[1]
KIND = 'player_points_next_game_base_v1'
REQUIRED = ['MIN_L10', 'MIN_L3', 'MIN_STD_L10', 'PPM_EWMA10', 'MIN_PROJ', 'MU', 'SIGMA']
# Descriptive settings; calculations are exclusively in the existing model module.
CONFIG = dict(min_l10=[10, 3], min_l3=[3, 2], ppm_ewma=dict(span=10, min_periods=3, adjust=False),
              residual_std=[20, 8], std_ddof=1, minutes_blend=[0.7, 0.3],
              volatility_threshold=8, volatility_multiplier=1.10, surge_threshold=6,
              surge_multiplier=1.15, sigma_clips=[[3, 12], [2.5, 20], [2.5, 25]],
              league_sigma_fallback=6.0, timing='next game includes latest completed game')


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def code_hashes():
    return {str(p.relative_to(ROOT)): sha256(p) for p in [Path(model.__file__), Path(__file__)]}


def sidecar(path):
    return Path(str(path) + '.metadata.json')


def quality(projections):
    n = len(projections)
    usable = np.isfinite(projections[['MU', 'SIGMA']]).all(axis=1) & (projections.SIGMA > 0)
    early = projections.GAMES_PLAYED < 3
    return dict(projection_rows=n, players=int(projections.PLAYER_ID.nunique()),
                usable_projections=int(usable.sum()), usable_denominator=n,
                insufficient_history=int((early & ~usable).sum()),
                unexpected_unusable=int((~early & ~usable).sum()),
                duplicate_player_ids=int(projections.PLAYER_ID.duplicated().sum()),
                duplicate_normalized_names=int(projections.PLAYER_NORM.duplicated().sum()),
                missing_required_names=int(projections.PLAYER_NORM.isna().sum()),
                required_outputs={c: dict(missing=int(projections[c].isna().sum()),
                    infinite=int(np.isinf(projections[c]).sum()), denominator=n) for c in REQUIRED})


def build(input_path, out_dir):
    input_path, out_dir = Path(input_path).resolve(), Path(out_dir).resolve()
    # Refuse ambiguous repeated records; no arbitrary deduplication or API fallback.
    input_hash = sha256(input_path)
    raw = pd.read_csv(input_path, dtype={'GAME_ID': str})
    required = ['PLAYER_ID', 'PLAYER_NAME', 'GAME_ID', 'GAME_DATE', 'MIN', 'PTS', 'TEAM_ID', 'MATCHUP']
    if set(required) - set(raw):
        raise ValueError(f'Missing input columns: {sorted(set(required) - set(raw))}')
    raw['GAME_DATE'] = pd.to_datetime(raw.GAME_DATE, errors='coerce')
    for col in ['MIN', 'PTS']:
        raw[col] = pd.to_numeric(raw[col], errors='coerce')
    if raw.duplicated(['PLAYER_ID', 'GAME_ID']).any():
        raise ValueError('Duplicate input player-game keys; resolve upstream before building')
    if np.isinf(raw[['MIN', 'PTS']]).any().any():
        raise ValueError('Infinite input MIN/PTS; resolve upstream before building')
    missing = raw[['PLAYER_ID', 'PLAYER_NAME', 'GAME_ID', 'GAME_DATE', 'MIN', 'PTS']].isna().any(axis=1)
    nonpositive = ~missing & (raw.MIN <= 0)
    historical = model.historical_features(raw)
    if historical.empty:
        raise ValueError('No eligible player-game records')
    projections, league_sigma = model.next_game_projections(historical)
    dq = quality(projections)
    if dq['unexpected_unusable'] or dq['duplicate_player_ids'] or dq['duplicate_normalized_names']:
        raise ValueError(f'Invalid projection output: {dq}')
    if not projections.PLAYER_NORM.fillna('').str.strip().ne('').all():
        raise ValueError('Missing normalized player name')
    dq.update(raw_records=len(raw), eligible_player_games=len(historical),
              eligible_players=int(historical.PLAYER_ID.nunique()),
              excluded_records=int(missing.sum() + nonpositive.sum()), exclusion_denominator=len(raw),
              exclusions=dict(missing_or_invalid_required_fields=int(missing.sum()),
                              nonpositive_minutes=int(nonpositive.sum())), duplicate_input_keys=0)
    if sha256(input_path) != input_hash:
        raise ValueError('Input changed during build')
    metadata = dict(schema_version=1, kind=KIND, generated_at_utc=datetime.now(timezone.utc).isoformat(),
        input=dict(path=os.path.relpath(input_path, out_dir), path_relative_to="artifact_directory", sha256=input_hash,
                   source_date_min=str(raw.GAME_DATE.min().date()), source_date_max=str(raw.GAME_DATE.max().date()),
                   eligible_date_min=str(historical.GAME_DATE.min().date()),
                   eligible_date_max=str(historical.GAME_DATE.max().date())),
        code=dict(source_sha256=code_hashes()), configuration=CONFIG,
        environment=dict(python=platform.python_version(), pandas=pd.__version__, numpy=np.__version__),
        league_sigma=float(league_sigma), quality=dq)
    # A new directory is mandatory, including when a previous build was interrupted.
    out_dir.mkdir(parents=True, exist_ok=False)
    output = out_dir / 'projections.csv'
    projections.to_csv(output, index=False)
    metadata['output'] = dict(filename=output.name, sha256=sha256(output))
    sidecar(output).write_text(json.dumps(metadata, indent=2, allow_nan=False) + '\n')
    return output, metadata


def validate(path, as_of=None, expected_through=None):
    """Return verified rows. No network, writes or implicit model selection fallback."""
    path = Path(path)
    as_of = date.fromisoformat(as_of) if isinstance(as_of, str) else as_of
    as_of = as_of or datetime.now(ZoneInfo('America/Los_Angeles')).date()
    expected_through = expected_through or os.environ.get('NBA_PROJECTION_EXPECTED_THROUGH') or None
    expected = date.fromisoformat(expected_through) if isinstance(expected_through, str) else expected_through
    expected = expected or as_of - timedelta(days=1)
    if expected >= as_of:
        raise ValueError('Expected-through date must precede as-of date')
    if not sidecar(path).is_file():
        raise ValueError('Unverified projection: missing metadata sidecar; build a new offline artifact')
    meta = json.loads(sidecar(path).read_text())
    if meta.get('schema_version') != 1 or meta.get('kind') != KIND:
        raise ValueError('Incompatible projection schema/kind (only corrected base artifacts supported)')
    if meta['configuration'] != CONFIG or meta['code']['source_sha256'] != code_hashes():
        raise ValueError('Incompatible calculation/build code or configuration; rebuild offline')
    if meta['output']['sha256'] != sha256(path):
        raise ValueError('Projection hash mismatch')
    if meta['input']['sha256'] != sha256(path.parent / meta['input']['path']):
        raise ValueError('Input hash mismatch; input has changed since generation')
    generated = datetime.fromisoformat(meta['generated_at_utc'])
    if generated.tzinfo is None or generated > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError('Invalid generation timestamp')
    latest = date.fromisoformat(meta['input']['eligible_date_max'])
    source_latest = date.fromisoformat(meta['input']['source_date_max'])
    if latest < expected:
        raise ValueError(f'Stale projection data: latest eligible game {latest}; required through {expected}. '
                         'Generation time does not establish data freshness.')
    if source_latest >= as_of or latest >= as_of:
        raise ValueError('Source includes games on/after as-of date; not a pregame artifact for that date')
    rows = pd.read_csv(path)
    needed = set(REQUIRED + ['PLAYER_ID', 'PLAYER_NORM', 'GAMES_PLAYED', 'GAME_DATE'])
    if needed - set(rows) or rows.empty:
        raise ValueError('Missing required projection columns or empty output')
    if {'MU_CTX', 'SIGMA_CTX'} & set(rows):
        raise ValueError('Context-adjusted columns are incompatible with base artifact metadata')
    counts = pd.to_numeric(rows.GAMES_PLAYED, errors='coerce')
    if not (np.isfinite(counts) & (counts >= 1) & (counts == np.floor(counts))).all():
        raise ValueError('Invalid observed game counts')
    q = quality(rows)
    if rows.PLAYER_ID.isna().any() or not rows.PLAYER_NORM.fillna('').str.strip().ne('').all():
        raise ValueError('Missing player identifiers')
    if q['duplicate_player_ids'] or q['duplicate_normalized_names'] or q['unexpected_unusable']:
        raise ValueError('Duplicate players/join names or unexpectedly unusable projections')
    for col in REQUIRED:
        # L3 needs two games, other mean features need three; sigma has a fallback.
        minimum = 1 if col == 'SIGMA' else 2 if col == 'MIN_L3' else 3
        if np.isinf(rows[col]).any() or (rows[col].isna() & (counts >= minimum)).any():
            raise ValueError(f'Unexpected missing/nonfinite output: {col}')
    if (rows.SIGMA <= 0).any() or not q['usable_projections']:
        raise ValueError('No usable projections or invalid sigma')
    dates = pd.to_datetime(rows.GAME_DATE, errors='coerce')
    if dates.isna().any() or dates.max().date() != latest or (dates.dt.date >= as_of).any():
        raise ValueError('Projection observation dates disagree with metadata/as-of date')
    for key, value in q.items():
        if meta['quality'].get(key) != value:
            raise ValueError(f'Quality summary mismatch: {key}')
    return rows
