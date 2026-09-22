"""Offline commands; explicit inputs, new output directories, no remote services."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import tempfile

import numpy as np
import pandas as pd
from propquant import artifacts,model,evaluation,performance,stability
from propquant.demo import synthetic_games,demo_config

PACKAGE=Path(__file__).resolve().parent
DEFAULT_CONFIG=PACKAGE/'config/historical_2018_19.json'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path,value):
    Path(path).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')


def source_hashes():
    return {p.name:sha(p) for p in sorted(PACKAGE.glob('*.py'))}


def check_config(config,input_path):
    for prefix in ['development','evaluation']:
        start=pd.Timestamp(config[prefix+'_start']);end=pd.Timestamp(config[prefix+'_end'])
        if start>end:raise ValueError('Invalid chronological block')
    if pd.Timestamp(config['development_end'])>=pd.Timestamp(config['evaluation_start']):
        raise ValueError('Development and evaluation blocks must not overlap')
    if config.get('input_sha256') and sha(input_path)!=config['input_sha256']:
        raise ValueError('Input hash does not match historical reproduction configuration')
    if config.get('model_sha256') and sha(model.__file__)!=config['model_sha256']:
        raise ValueError('Model source differs from frozen release configuration')


def charts(summary,out):
    os.environ.setdefault('MPLCONFIGDIR',str(Path(tempfile.gettempdir())/'propquant-mpl'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    block=summary['performance']['evaluation']
    prefix='SYNTHETIC DEMO — ' if summary['dataset_kind']=='synthetic' else 'Historical evaluation — '
    fig,ax=plt.subplots(figsize=(7,4),layout='constrained')
    bars=ax.bar(['Frozen base','Previous-10 baseline'],[block['methods'][m]['mae'] for m in ['model','baseline']],color=['#157a86','#d9823b'])
    ax.bar_label(bars,fmt='%.3f',padding=3)
    ax.set(ylabel='MAE (points)',title=prefix+'paired prediction error')
    ax.spines[['top','right']].set_visible(False)
    fig.savefig(out/'mae.png',dpi=160);plt.close(fig)
    return matplotlib.__version__


def run_evaluation(input_path,out_dir,config):
    input_path=Path(input_path).resolve();out=Path(out_dir).resolve()
    check_config(config,input_path)
    input_hash=sha(input_path)
    raw=pd.read_csv(input_path,dtype={'GAME_ID':str})
    out.mkdir(parents=True,exist_ok=False)
    rows=evaluation.compare_rows(raw,config,progress=True)
    paired=rows.loc[rows.PAIRED].copy()
    if any(paired.loc[paired.SPLIT==s].empty for s in ['development','evaluation']):
        raise ValueError('Both chronological blocks need matched predictions')
    stability_rows=stability.add_features(raw,paired)
    cutoffs=stability.development_cutoffs(stability_rows)
    if 'expected_stability_cutoffs' in config and cutoffs!=config['expected_stability_cutoffs']:
        raise ValueError('Development cutoffs differ from frozen historical reference')
    # Persist development boundaries before scoring any stability groups.
    write_json(out/'development_cutoffs.json',cutoffs)
    stability_rows=stability.assignments(stability_rows,cutoffs)
    summary=dict(schema_version=1,dataset_kind=config.get('dataset_kind','user_supplied'),
        generated_at_utc=datetime.now(timezone.utc).isoformat(),configuration=config,
        input=dict(path=os.path.relpath(input_path,out),path_relative_to='artifact_directory',sha256=input_hash,
                   date_min=str(rows.GAME_DATE.min().date()),date_max=str(rows.GAME_DATE.max().date())),
        code_sha256=source_hashes(),environment=dict(python=platform.python_version(),pandas=pd.__version__,numpy=np.__version__),
        blocks={},performance={},stability={})
    for split in ['development','evaluation']:
        block=rows.loc[rows.SPLIT==split];matched=paired.loc[paired.SPLIT==split]
        summary['blocks'][split]=evaluation.block_summary(block)
        summary['performance'][split]=performance.measures(matched)
        boot=performance.bootstrap_dates(matched)
        boot.to_csv(out/f'{split}_performance_bootstrap.csv',index=False)
        summary['performance'][split]['bootstrap']={c:[float(v) for v in boot[c].quantile([.025,.975])] for c in boot}
        group=stability_rows.loc[stability_rows.SPLIT==split]
        summary['stability'][split]=stability.block_results(group)
        draws,intervals=stability.bootstrap_contrasts(group)
        draws.to_csv(out/f'{split}_stability_bootstrap.csv',index=False)
        summary['stability'][split]['intervals']=intervals
    summary['monthly_performance']={month:performance.measures(g) for month,g in paired.groupby(paired.GAME_DATE.dt.strftime('%Y-%m'),sort=True)}
    summary['monthly_stability']={month:stability.block_results(g) for month,g in stability_rows.groupby(stability_rows.GAME_DATE.dt.strftime('%Y-%m'),sort=True)}
    summary['bootstrap']=dict(draws=performance.DRAWS,seed=performance.SEED,unit='whole game date',interval='95% percentile',
        limitations='Preserves within-date dependence; serial dependence across dates remains. Frozen stability memberships/cutoffs.')
    rows.to_csv(out/'comparison.csv',index=False)
    stability_rows.drop(columns=['MIN'],errors='ignore').to_csv(out/'stability_assignments.csv',index=False)
    summary['environment']['matplotlib']=charts(summary,out)
    if sha(input_path)!=input_hash:raise ValueError('Input changed during evaluation')
    write_json(out/'metrics.json',summary)
    m=summary['performance']['evaluation']
    heading='Synthetic workflow demonstration (not empirical NBA evidence)' if summary['dataset_kind']=='synthetic' else 'Offline historical evaluation'
    report=f'''# {heading}

Source dates: {summary['input']['date_min']} through {summary['input']['date_max']}.
Generation UTC: {summary['generated_at_utc']}.

| Method | Evaluation MAE | RMSE | Within ±5 points |
| --- | ---: | ---: | ---: |
| Frozen base | {m['methods']['model']['mae']:.6f} | {m['methods']['model']['rmse']:.6f} | {m['methods']['model']['within_5_percent']:.2f}% |
| Previous-10 baseline | {m['methods']['baseline']['mae']:.6f} | {m['methods']['baseline']['rmse']:.6f} | {m['methods']['baseline']['within_5_percent']:.2f}% |

[MAE chart](mae.png) · [Full metrics and provenance](metrics.json)

Signed error is prediction minus actual. Stability rules are diagnostics and are not applied to forecasts.
Historical reproduction is retrospective, conditional on observed positive-minute appearances, and uses previously explored data.
'''
    (out/'report.md').write_text(report)
    return summary


def run_demo(out_dir):
    out=Path(out_dir).resolve();out.mkdir(parents=True,exist_ok=False)
    (out/'synthetic').mkdir()
    source=out/'synthetic/player_games.csv'
    synthetic_games().to_csv(source,index=False)
    projection,metadata=artifacts.build(source,out/'projections')
    artifacts.validate(projection,as_of='2025-01-31')
    run_evaluation(source,out/'evaluation',demo_config())
    q=metadata['quality']
    report=f'''# PropQuant synthetic demonstration

All players, teams and games here are fictional. This verifies software behavior; it is not a measured NBA forecasting result.

- Input rows: {q['raw_records']}; eligible appearances: {q['eligible_player_games']}.
- Projection rows: {q['projection_rows']}; usable: {q['usable_projections']}.
- Expected insufficient-history rows: {q['insufficient_history']}; unexpectedly unusable: {q['unexpected_unusable']}.
- Source ends on {metadata['input']['source_date_max']}; generated at {metadata['generated_at_utc']}.
- Artifact check passed for the explicit example as-of date 2025-01-31.

[Projections](projections/projections.csv) · [Quality/provenance](projections/projections.csv.metadata.json) · [Synthetic evaluation](evaluation/report.md)

The included historical findings under docs/ are separate empirical results and were not calculated from this fixture.
'''
    (out/'report.md').write_text(report)
    print(report)
    return metadata


def main():
    parser=argparse.ArgumentParser(description='PropQuant: offline NBA points forecasting and evaluation')
    commands=parser.add_subparsers(dest='command',required=True)
    demo=commands.add_parser('demo',help='Run deterministic fictional-data demonstration')
    demo.add_argument('--out-dir',type=Path,required=True)
    build=commands.add_parser('project',help='Generate next-game projections from local CSV')
    build.add_argument('--input',type=Path,required=True);build.add_argument('--out-dir',type=Path,required=True)
    check=commands.add_parser('check',help='Validate projection artifact and source-date freshness')
    check.add_argument('--projection',type=Path,required=True);check.add_argument('--as-of');check.add_argument('--expected-through')
    evaluate=commands.add_parser('evaluate',help='Chronological baseline benchmark plus fixed stability analysis')
    evaluate.add_argument('--input',type=Path,required=True);evaluate.add_argument('--out-dir',type=Path,required=True)
    evaluate.add_argument('--config',type=Path,default=DEFAULT_CONFIG)
    args=parser.parse_args()
    try:
        if args.command=='demo':run_demo(args.out_dir)
        elif args.command=='project':
            path,meta=artifacts.build(args.input,args.out_dir)
            print(f'Generated {path}\nSource latest game: {meta["input"]["source_date_max"]}')
            print(json.dumps(meta['quality'],indent=2))
        elif args.command=='check':
            rows=artifacts.validate(args.projection,args.as_of,args.expected_through)
            print(f'Artifact verified: {len(rows)} rows; {artifacts.quality(rows)["usable_projections"]} usable')
        else:
            run_evaluation(args.input,args.out_dir,json.loads(args.config.read_text()))
            print(f'Wrote {args.out_dir / "report.md"}')
    except (ValueError,OSError,KeyError,TypeError) as exc:
        parser.exit(2,f'PropQuant: {exc}\n')


if __name__=='__main__':
    main()
