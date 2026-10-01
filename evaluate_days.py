"""Predeclared day-disjoint stress test; never replaces the dashboard model."""
import json
import time
from pathlib import Path
from collections import Counter
import pandas as pd
import engine

ROOT=Path(__file__).resolve().parent
DESIGN='Train: Monday, Tuesday, Friday. Validation: Wednesday. Test: Thursday (both captures). Days are disjoint; this is not a chronological split.'


def run(progress=print):
    manifest=json.loads((ROOT.parent/'data/fullweek/source.json').read_text())
    all_paths=[Path(x['path']) for x in manifest['files']]
    by_split={'train':[p for p in all_paths if p.name.startswith(('Monday','Tuesday','Friday'))],
              'validation':[p for p in all_paths if p.name.startswith('Wednesday')],
              'test':[p for p in all_paths if p.name.startswith('Thursday')]}
    # Fixed before reading Thursday outcomes. Sample sizes fit the user's 8 GB laptop.
    limits={'train':40000,'validation':20000,'test':60000}
    frames={};scanned={}
    for split,paths in by_split.items():
        if not paths:raise ValueError('Full-week dataset is incomplete.')
        progress('Sampling '+split+' capture days')
        frames[split],scanned[split]=engine.load_data(paths,limits[split])
    frames['scanned_rows']=sum(scanned.values());frames['design']=DESIGN
    previous=ROOT/'artifacts/evaluation.json'
    rerun=previous.exists()
    frames['evaluation_note']='Thursday was excluded from fitting, preprocessing, threshold setting and classifier/policy selection. '+('This rerun corrects overlap detection across numeric dtypes and retained features; the original day split, model settings and selection rules are unchanged. Thursday outcomes were already inspected, so this is not a fresh test.' if rerun else 'This is the first evaluation of this fixed day split in this project; future reruns reuse this test.')
    if rerun and not (ROOT/'artifacts/evaluation-initial.json').exists():
        (ROOT/'artifacts/evaluation-initial.json').write_bytes(previous.read_bytes())
    output=ROOT/'artifacts/day-held-out'
    bundle=engine.train(all_paths,progress=progress,source='CIC-IDS2017 full-week mirror / day-disjoint stress test',partitions=frames,artifacts_dir=output)
    records=bundle['records'];m=bundle['metadata']
    training_labels=sorted(bundle['rf'].classes_.tolist());test_labels=sorted(set(r['actual'] for r in records))
    per_class={}
    for label in test_labels:
        rows=[r for r in records if r['actual']==label]
        per_class[label]={'support':len(rows),'alert_rate':sum(r['status']!='Benign' for r in rows)/len(rows),
                          'previously_seen_in_training':label in training_labels}
    result={'evaluation_id':m['run_id'],'created_at':m['trained_at'],'design':DESIGN,'evaluation_note':frames['evaluation_note'],
            'source_revision':manifest['revision'],'dataset_rows':manifest['total_rows'],
            'files':{split:[p.name for p in paths] for split,paths in by_split.items()},'scanned_rows':scanned,
            'sample_limits':limits,'train_rows':m['train_rows'],'validation_rows':m['validation_rows'],'test_rows':m['test_rows'],
            'removed_overlap_or_duplicates':m['split_cleaning'],'training_labels':training_labels,'test_labels':test_labels,
            'unseen_test_labels':[label for label in test_labels if label not in training_labels],
            'classifier':m['operational_classifier'],'alert_policy':m['alert_policy'],
            'models':{name:engine.binary_metrics([r['actual'] for r in records],flags) for name,flags in {
                'Random Forest':[r['random_forest']!='BENIGN' for r in records],
                'XGBoost':[r['xgboost']!='BENIGN' for r in records],
                'Isolation Forest':[r['isolation_flag'] for r in records],
                'Autoencoder':[r['autoencoder_flag'] for r in records],
                'Selected alerts':[r['status']!='Benign' for r in records]}.items()},
            'per_class':per_class,'excluded_rare_training_classes':m['excluded_rare_classes'],
            'limitations':['All five days are represented, but model fitting/evaluation uses bounded uniform samples, not every row.',
                           'Attack categories vary by day. Unseen test categories measure transfer of binary alerting, not correct identification of novel attack names.',
                           'Rare classes have small support; their estimates are unstable. Classes below 15 training samples are excluded from fitting.',
                           'Wednesday validation itself contains categories absent from training. Validation F1 and anomaly policy reflect that distribution.',
                           'Feature-identical overlaps and conflicting duplicate rows are excluded from held-out partitions.',
                           'Same lab and dataset; an external-network evaluation is still needed. No claim of production or zero-day reliability.',
                           'The existing Friday dashboard model is unchanged; these results belong to a separately fitted evaluation model.']}
    tmp=ROOT/'artifacts/evaluation.tmp';tmp.write_text(json.dumps(result,indent=2),encoding='utf-8');tmp.replace(ROOT/'artifacts/evaluation.json')
    progress('Day-held-out evaluation saved')
    return result


if __name__=='__main__':
    result=run(lambda message:print(message,flush=True))
    print(json.dumps({'classifier':result['classifier'],'test_rows':result['test_rows'],'unseen':result['unseen_test_labels'],'alerts':result['models']['Selected alerts']}),flush=True)
