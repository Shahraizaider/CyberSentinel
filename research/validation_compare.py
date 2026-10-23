"""Compare two frozen CV winners on the existing validation split; save JSON only."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import time
import warnings

import joblib
import numpy as np
import pandas as pd
import sklearn
from threadpoolctl import threadpool_limits
import xgboost

import engine
from research import rf_search, xgb_search

ROOT = rf_search.ROOT
PLAN = ROOT / 'research/validation-plan.json'
NAMES = ('Random Forest', 'XGBoost')
REFERENCE_PATHS = {
    'Random Forest': 'research/results/rf-gridsearch-2026-10-15-verified.json',
    'XGBoost': 'research/results/xgb-gridsearch-2026-10-16-checked.json',
}
RULE = 'strict_macro_f1_gain_no_extra_false_alarms_no_extra_missed_attacks'
TOLERANCE = 1e-12


def versions():
    return {'python': platform.python_version(), 'sklearn': sklearn.__version__,
            'numpy': np.__version__, 'pandas': pd.__version__, 'xgboost': xgboost.__version__}


def check_plan(plan):
    """Fail closed if a recorded experiment dependency or declared rule changed."""
    if (plan['schema_version'] != 1 or plan['selection_rule'] != RULE
            or plan['macro_f1_tolerance'] != TOLERANCE
            or plan['anomaly_policy'] != 'excluded_from_comparison_keep_saved_policy'
            or plan['automatic_promotion'] is not False
            or plan['active_classifier'] not in NAMES
            or plan['candidate_order'] != list(NAMES)):
        raise ValueError('Unsupported validation plan or decision rule.')
    if plan['versions'] != versions():
        raise ValueError('Library versions differ from the frozen plan.')
    for name, expected in plan['code_sha256'].items():
        if rf_search.sha256(ROOT / name) != expected:
            raise ValueError('Research dependency changed: ' + name)
    references = {}
    for name, path in REFERENCE_PATHS.items():
        entry = plan['candidates'][name]
        if entry['report_path'] != path or rf_search.sha256(ROOT / path) != entry['report_sha256']:
            raise ValueError('CV report differs from the frozen plan: ' + name)
        reference = json.loads((ROOT / path).read_text(encoding='utf-8'))
        prefix = 'rf' if name == 'Random Forest' else 'xgb'
        if (entry['params'] != reference['search']['best']['params']
                or entry['fixed_params'] != reference['configuration'][prefix + '_fixed_params']
                or reference['search']['best']['status'] != 'ok'
                or reference['reference_run_id'] != plan['reference_run_id']
                or reference['protocol']['outer_validation_scored']
                or reference['protocol']['outer_test_scored']):
            raise ValueError('Frozen settings do not match the recorded CV winner.')
        references[name] = reference
    return references


def validation_partition(frame, bundle):
    x, y, _, _ = engine.prepare_data(engine.normalize(frame))
    indices = rf_search.outer_indices(y)
    if any(indices[name].tolist() != bundle['split_indices'][name] for name in indices):
        raise ValueError('Outer partition indices differ from the saved run.')
    rows = indices['validation']
    # No test matrix or test predictions are constructed here.
    return x.iloc[rows].copy(), y.iloc[rows].copy()


def build_candidates(plan):
    factories = {'Random Forest': rf_search.build_pipeline, 'XGBoost': xgb_search.build_pipeline}
    candidates = {}
    for name in plan['candidate_order']:
        prefix = 'rf' if name == 'Random Forest' else 'xgb'
        entry = plan['candidates'][name]
        params = {prefix + '__' + key: value for key, value in entry['fixed_params'].items()}
        params.update(entry['params'])
        candidates[name] = factories[name]().set_params(**params)
    return candidates


def score_predictions(y, predicted, labels):
    truth, predicted = np.asarray(y), np.asarray(predicted)
    if (truth.ndim != 1 or predicted.shape != truth.shape or not len(truth)
            or set(truth) != set(labels) or not set(predicted).issubset(labels)
            or 'BENIGN' not in labels or len(labels) < 2):
        raise ValueError('Validation requires aligned predictions and every declared class.')
    metrics = engine.supervised_metrics(truth, predicted, labels)
    # Keep the multiclass and binary alert definitions explicit in the JSON.
    return {
        'accuracy': metrics['accuracy'], 'macro_f1': metrics['macro_f1'],
        'weighted_f1': metrics['weighted_f1'],
        'per_class': {label: {**metrics['report'][label],
                             'support': int(metrics['report'][label]['support'])} for label in labels},
        'confusion_matrix': {'labels': list(labels), 'rows': 'actual', 'columns': 'predicted',
                             'counts': metrics['confusion']},
        'binary_alerts': {key: metrics[key] for key in
                          ('precision', 'recall', 'f1', 'false_alarm_rate', 'tp', 'fp', 'fn', 'tn')},
    }


def prediction_hash(x, predicted):
    payload = {'indices': x.index.tolist(), 'predictions': np.asarray(predicted).tolist()}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def data_hash(x, y):
    fingerprint = hashlib.sha256(json.dumps(x.columns.tolist()).encode())
    fingerprint.update(pd.util.hash_pandas_object(x, index=True).to_numpy(dtype='<u8').tobytes())
    fingerprint.update(pd.util.hash_pandas_object(y, index=True).to_numpy(dtype='<u8').tobytes())
    return fingerprint.hexdigest()


def predict_saved(bundle, x):
    # Only the validation features pass through the already fitted application imputer.
    transformed = engine.signed_log(bundle['imputer'].transform(x[bundle['features']]))
    return {'Random Forest': bundle['rf'].predict(transformed),
            'XGBoost': bundle['encoder'].inverse_transform(bundle['xgb'].predict(transformed).astype(int))}


def fit_and_compare(candidates, bundle, train_x, train_y, validation_x, validation_y):
    if set(train_x.index) & set(validation_x.index):
        raise ValueError('Training and validation rows overlap.')
    if not train_x.index.equals(train_y.index) or not validation_x.index.equals(validation_y.index):
        raise ValueError('Feature and label indices are not aligned.')
    labels = sorted(train_y.unique().tolist())
    if set(validation_y) != set(labels):
        raise ValueError('Validation must contain every retained training class.')
    saved_predictions = predict_saved(bundle, validation_x)
    saved = {name: {'metrics': score_predictions(validation_y, predicted, labels),
                    'prediction_sha256': prediction_hash(validation_x, predicted)}
             for name, predicted in saved_predictions.items()}
    results = {}
    for name, candidate in candidates.items():
        start = time.perf_counter()
        candidate.fit(train_x, train_y)
        fit_seconds = time.perf_counter() - start
        start = time.perf_counter()
        predicted = candidate.predict(validation_x)
        predict_seconds = time.perf_counter() - start
        metrics = score_predictions(validation_y, predicted, labels)
        results[name] = {
            'metrics': metrics, 'prediction_sha256': prediction_hash(validation_x, predicted),
            'fit_seconds': fit_seconds, 'validation_predict_seconds': predict_seconds,
            'feature_count': int(candidate.named_steps['variance'].get_support().sum()),
            'prediction_disagreements_with_saved_same_family': int(np.count_nonzero(predicted != saved_predictions[name])),
            'macro_f1_delta_from_saved_same_family': metrics['macro_f1'] - saved[name]['metrics']['macro_f1'],
        }
    return saved, results


def decide(results, baseline, active):
    """Shortlist for later review only; never replace an application model."""
    eligible, checks = [], {}
    for name in NAMES:
        metrics = results[name]['metrics']
        delta = metrics['macro_f1'] - baseline['macro_f1']
        checks[name] = {
            'macro_f1_delta_from_active': delta,
            'strict_macro_f1_gain': bool(delta > TOLERANCE),
            'no_extra_false_alarms': bool(metrics['binary_alerts']['fp'] <= baseline['binary_alerts']['fp']),
            'no_extra_missed_attacks': bool(metrics['binary_alerts']['fn'] <= baseline['binary_alerts']['fn']),
        }
        checks[name]['eligible_for_later_review'] = all(checks[name][key] for key in
            ('strict_macro_f1_gain', 'no_extra_false_alarms', 'no_extra_missed_attacks'))
        if checks[name]['eligible_for_later_review']:
            eligible.append(name)
    selected = None
    if eligible:
        maximum = max(results[name]['metrics']['macro_f1'] for name in eligible)
        tied = [name for name in eligible if maximum - results[name]['metrics']['macro_f1'] <= TOLERANCE]
        selected = active if active in tied else tied[0]
    return {'rule': RULE, 'reference': 'saved ' + active + ' classifier only', 'checks': checks,
            'candidate_for_later_review': selected,
            'outcome': 'review_candidate_separately' if selected else 'retain_current_model',
            'model_promoted': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=ROOT.parent / 'data')
    parser.add_argument('--output', type=Path, required=True, help='New JSON file under research/results')
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(rf_search.RESULTS.resolve()) or output.suffix != '.json' or output.exists():
        parser.error('Choose a new .json file under research/results.')
    started = time.perf_counter()
    plan_hash = rf_search.sha256(PLAN)
    plan = json.loads(PLAN.read_text(encoding='utf-8'))
    references = check_plan(plan)
    protected = [ROOT / 'artifacts' / name for name in ('model.joblib', 'metrics.json', 'predictions.csv')]
    before = {path.name: rf_search.sha256(path) for path in protected}
    if before != plan['operational_artifacts']:
        raise ValueError('Operational artifacts differ from the frozen plan.')
    bundle = joblib.load(protected[0])  # Only the hash-checked, locally generated application bundle.
    if (bundle['metadata']['run_id'] != plan['reference_run_id']
            or bundle['metadata']['operational_classifier'] != plan['active_classifier']):
        raise ValueError('Active model differs from the frozen plan.')
    source = references['Random Forest']['source']
    entries = {entry['name']: entry for entry in source['files']}
    if set(entries) != set(rf_search.FRIDAY_FILES):
        raise ValueError('This comparison requires the same three Friday sources.')
    paths = [args.data_dir / name for name in rf_search.FRIDAY_FILES]
    for path in paths:
        if rf_search.sha256(path) != entries[path.name]['sha256']:
            raise ValueError('Source checksum mismatch: ' + path.name)
    frame, scanned = engine.load_data(paths, limit=30000)
    train_x, train_y, protocol = rf_search.training_partition(frame)
    rf_search.verify_reference(train_x, train_y, protocol, bundle)
    xgb_search.verify_reference(frame, train_x, train_y, protocol, bundle)
    _, fold_metadata = rf_search.cv_folds(train_x, train_y)
    for reference in references.values():
        xgb_search.verify_rf_protocol(reference, protocol, fold_metadata, plan['reference_run_id'])
    validation_x, validation_y = validation_partition(frame, bundle)
    del frame
    candidates = build_candidates(plan)
    print(f'Frozen validation comparison: {len(train_x)} training rows, {len(validation_x)} validation rows, two fits.', flush=True)
    with warnings.catch_warnings(record=True) as caught, threadpool_limits(limits=1):
        warnings.simplefilter('always')
        saved, results = fit_and_compare(candidates, bundle, train_x, train_y, validation_x, validation_y)
    decision = decide(results, saved[plan['active_classifier']]['metrics'], plan['active_classifier'])
    after = {path.name: rf_search.sha256(path) for path in protected}
    if before != after or plan_hash != rf_search.sha256(PLAN):
        raise RuntimeError('Application artifacts or plan changed during comparison; report not written.')
    code_files = ('engine.py', 'research/rf_search.py', 'research/xgb_search.py', 'research/validation_compare.py')
    report = {
        'experiment': 'Frozen Friday validation regression comparison',
        'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'reference_run_id': plan['reference_run_id'], 'versions': versions(),
        'plan': {'path': PLAN.relative_to(ROOT).as_posix(), 'sha256': plan_hash},
        'code_sha256': {name: rf_search.sha256(ROOT / name) for name in code_files},
        'cv_references': plan['candidates'], 'source': {**source, 'scanned_rows': scanned},
        'protocol': {**protocol, 'outer_split_matches_saved_run': True,
                     'validation_class_counts': rf_search.counts(validation_y),
                     'validation_data_sha256': data_hash(validation_x, validation_y),
                     'outer_validation_scored': True, 'outer_test_scored': False,
                     'fit_count': 2, 'workers': 1, 'thread_limit': 1,
                     'anomaly_policy': plan['anomaly_policy'],
                     'saved_alert_policy': {key: bundle['metadata']['alert_policy'][key] for key in
                                             ('name', 'use_isolation', 'use_autoencoder')},
                     'saved_thresholds': bundle['metadata']['thresholds']},
        'saved_classifiers': saved, 'refitted_candidates': results, 'decision': decision,
        'warnings': [str(item.message).replace(str(ROOT), '<project>') for item in caught],
        'seconds': round(time.perf_counter() - started, 3),
        'operational_artifacts': {'before': before, 'after': after, 'unchanged': True},
        'limitations': [
            'This validation split previously informed application model and alert-policy selection; it is regression evidence, not fresh independent evaluation.',
            'Historical duplicate/conflict and rare-class cleanup preceded the outer partition; Friday rows share capture conditions.',
            'Small minority-class support limits conclusions. No unseen-day or live-network reliability claim.',
            'Only classifier predictions are compared. Isolation Forest, autoencoder and saved thresholds are neither fitted nor used to select a new alert policy.',
            'Two frozen CV winners are refitted on outer training only. No further search, early stopping, test scoring or model promotion.',
        ],
    }
    rf_search.write_report(report, output)
    print(json.dumps({'report': output.relative_to(ROOT).as_posix(), 'decision': decision,
                      'macro_f1': {name: row['metrics']['macro_f1'] for name, row in results.items()},
                      'operational_artifacts_unchanged': True}), flush=True)


if __name__ == '__main__':
    main()
