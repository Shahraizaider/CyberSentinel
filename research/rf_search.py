"""First bounded GridSearchCV experiment; writes a report, never an app model."""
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
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import VarianceThreshold
from sklearn.impute import SimpleImputer
from sklearn.metrics import f1_score, make_scorer
from sklearn.model_selection import GridSearchCV, ParameterGrid, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer
from threadpoolctl import threadpool_limits

import engine

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / 'research/results'
RF_GRID = {'rf__n_estimators': [80, 120], 'rf__max_depth': [8, 16], 'rf__min_samples_leaf': [2, 4]}
BASELINE = {'rf__n_estimators': 120, 'rf__max_depth': 16, 'rf__min_samples_leaf': 2}
FRIDAY_FILES = (
    'Friday-WorkingHours-Afternoon-DDos.pcap_ISCX.csv.parquet',
    'Friday-WorkingHours-Afternoon-PortScan.pcap_ISCX.csv.parquet',
    'Friday-WorkingHours-Morning.pcap_ISCX.csv.parquet',
)


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def counts(y):
    return {str(label): int(count) for label, count in pd.Series(y).value_counts().sort_index().items()}


def outer_indices(y):
    """Reproduce the existing benchmark's exact index order and both split calls."""
    train, rest = train_test_split(np.arange(len(y)), test_size=.4, stratify=y, random_state=engine.SEED)
    validation, test = train_test_split(rest, test_size=.5, stratify=np.asarray(y)[rest], random_state=engine.SEED)
    return {'train': train, 'validation': validation, 'test': np.sort(test)}


def training_partition(frame):
    # Preserve the historical cohort cleanup; learned CV preprocessing is below.
    x, y, removed, excluded = engine.prepare_data(engine.normalize(frame))
    indices = outer_indices(y)
    xt, yt = x.iloc[indices['train']].copy(), y.iloc[indices['train']].copy()
    fingerprint = hashlib.sha256(json.dumps(xt.columns.tolist()).encode())
    fingerprint.update(pd.util.hash_pandas_object(xt, index=True).to_numpy(dtype='<u8').tobytes())
    fingerprint.update(pd.util.hash_pandas_object(yt, index=True).to_numpy(dtype='<u8').tobytes())
    protocol = {
        'sampled_rows': len(frame), 'usable_rows': len(x),
        'duplicates_or_conflicts_removed': removed, 'excluded_rare_classes': excluded,
        'outer_rows': {name: len(rows) for name, rows in indices.items()},
        'class_counts': counts(yt), 'cohort_class_counts': counts(y),
        'raw_numeric_columns': x.columns.tolist(), 'training_data_sha256': fingerprint.hexdigest(),
    }
    return xt, yt, protocol


def cv_folds(x, y):
    support = counts(y)
    if 'BENIGN' not in support or len(support) < 2:
        raise ValueError('Cross-validation needs BENIGN and at least one attack class.')
    if min(support.values()) < 3:
        raise ValueError('Three-fold CV needs at least three training rows in every class.')
    folds = list(StratifiedKFold(n_splits=3, shuffle=True, random_state=engine.SEED).split(x, y))
    metadata = []
    for index, (train, validation) in enumerate(folds):
        train_counts, validation_counts = counts(np.asarray(y)[train]), counts(np.asarray(y)[validation])
        if set(train_counts) != set(support) or set(validation_counts) != set(support):
            raise ValueError('Every CV fold must contain every retained class.')
        metadata.append({'fold': index + 1, 'train_rows': len(train), 'validation_rows': len(validation),
                         'train_class_counts': train_counts, 'validation_class_counts': validation_counts})
    return folds, metadata


def build_pipeline():
    return Pipeline([
        ('imputer', SimpleImputer(strategy='median', keep_empty_features=True)),
        ('variance', VarianceThreshold()),
        ('signed_log', FunctionTransformer(engine.signed_log)),
        ('rf', RandomForestClassifier(class_weight='balanced_subsample', random_state=engine.SEED, n_jobs=1)),
    ])


def attack_recall(y, predicted):
    return engine.binary_metrics(y, np.asarray(predicted) != 'BENIGN')['recall']


def macro_f1(y, predicted):
    # A wrapper avoids inferring pos_label=1 for two string-labelled classes.
    return f1_score(y, predicted, average='macro', zero_division=0)


def false_alarm_rate(y, predicted):
    return engine.binary_metrics(y, np.asarray(predicted) != 'BENIGN')['false_alarm_rate']


def build_search(folds, param_grid=None):
    return GridSearchCV(
        build_pipeline(), RF_GRID if param_grid is None else param_grid,
        scoring={'macro_f1': make_scorer(macro_f1),
                 'attack_recall': make_scorer(attack_recall),
                 'neg_false_alarm_rate': make_scorer(false_alarm_rate, greater_is_better=False)},
        refit='macro_f1', cv=folds, n_jobs=1, pre_dispatch=1,
        error_score=np.nan, return_train_score=False, verbose=2,
    )


def finite(value):
    return float(value) if np.isfinite(value) else None


def summarize_search(search):
    result, candidates = search.cv_results_, []
    metrics = [('macro_f1', 'macro_f1', 1), ('attack_recall', 'attack_recall', 1),
               ('false_alarm_rate', 'neg_false_alarm_rate', -1)]
    for index, params in enumerate(result['params']):
        fold_scores = [{ 'fold': fold + 1, **{
            name: finite(sign * result[f'split{fold}_test_{key}'][index]) for name, key, sign in metrics
        }} for fold in range(search.n_splits_)]
        candidates.append({
            'params': params, 'status': 'ok' if all(f[name] is not None for f in fold_scores for name, _, _ in metrics) else 'failed',
            'rank_macro_f1': int(result['rank_test_macro_f1'][index]), 'fold_scores': fold_scores,
            'mean': {name: finite(sign * result[f'mean_test_{key}'][index]) for name, key, sign in metrics},
            'std': {name: finite(result[f'std_test_{key}'][index]) for name, key, _ in metrics},
            'mean_fit_seconds': finite(result['mean_fit_time'][index]),
            'std_fit_seconds': finite(result['std_fit_time'][index]),
            'mean_score_seconds': finite(result['mean_score_time'][index]),
        })
    best = candidates[search.best_index_]
    if best['status'] != 'ok' or best['mean']['macro_f1'] is None:
        raise ValueError('No fully scored candidate was selected; do not publish a successful search.')
    baseline = next((candidate for candidate in candidates if candidate['params'] == BASELINE), None)
    baseline_score = baseline['mean']['macro_f1'] if baseline else None
    return {
        'candidates': candidates, 'best': best, 'baseline': baseline,
        'cv_macro_f1_delta_from_baseline': best['mean']['macro_f1'] - baseline_score if baseline_score is not None else None,
        'refit_seconds': float(search.refit_time_),
        'refit_feature_count': int(search.best_estimator_.named_steps['variance'].get_support().sum()),
    }


def verify_reference(x, y, protocol, bundle):
    # Reconstruct the index arrays using the same cohort order, not rounded counts.
    frame_rows = protocol['usable_rows']
    saved = bundle['split_indices']
    if sorted(sum((list(saved[name]) for name in ('train', 'validation', 'test')), [])) != list(range(frame_rows)):
        raise ValueError('Saved split does not cover this cohort.')
    if x.index.tolist() != saved['train']:
        raise ValueError('Reconstructed training indices differ from the saved run.')
    if protocol['sampled_rows'] != bundle['metadata']['sampled_rows']:
        raise ValueError('Sample size differs from the saved run.')
    features = x.columns[x.nunique(dropna=True) > 1].tolist()
    if features != bundle['features']:
        raise ValueError('Reconstructed training features differ from the saved run.')
    for name, value in BASELINE.items():
        if bundle['rf'].get_params()[name.removeprefix('rf__')] != value:
            raise ValueError('The declared RF baseline differs from the saved model.')


def write_report(report, path):
    path = Path(path).resolve()
    if not path.is_relative_to(RESULTS.resolve()) or path.suffix != '.json':
        raise ValueError('Reports must be JSON files under research/results; app artifacts cannot be overwritten.')
    payload = json.dumps(report, indent=2, allow_nan=False) + '\n'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=ROOT.parent / 'data')
    parser.add_argument('--output', type=Path, required=True, help='New .json path under research/results')
    args = parser.parse_args()
    # Reject an unsafe or already used output before any expensive fitting.
    output = args.output.resolve()
    if not output.is_relative_to(RESULTS.resolve()) or output.suffix != '.json' or output.exists():
        parser.error('Choose a new .json file under research/results.')
    started = time.perf_counter()
    manifest = json.loads((ROOT / 'provenance/source.json').read_text(encoding='utf-8'))
    entries = {entry['name']: entry for entry in manifest['files']}
    if set(entries) != set(FRIDAY_FILES):
        raise ValueError('This experiment requires the declared three-file Friday subset.')
    paths = [args.data_dir / name for name in FRIDAY_FILES]
    for path in paths:
        if sha256(path) != entries[path.name]['sha256']:
            raise ValueError('Source checksum mismatch: ' + path.name)
    protected = [ROOT / 'artifacts' / name for name in ('model.joblib', 'metrics.json', 'predictions.csv')]
    before = {path.name: sha256(path) for path in protected}
    bundle = joblib.load(protected[0])  # Only this application's locally generated trusted bundle.
    frame, scanned = engine.load_data(paths, limit=30000)
    x, y, protocol = training_partition(frame)
    verify_reference(x, y, protocol, bundle)
    # Check both reserved index arrays independently of the training-only search input.
    _, all_y, _, _ = engine.prepare_data(engine.normalize(frame))
    reconstructed = outer_indices(all_y)
    if any(reconstructed[name].tolist() != bundle['split_indices'][name] for name in reconstructed):
        raise ValueError('Reconstructed outer partitions differ from the saved run.')
    del frame, all_y
    folds, fold_metadata = cv_folds(x, y)
    search = build_search(folds)
    print(f"Training-only RF search: {len(x)} rows, 8 candidates x 3 folds, one worker; then one refit.", flush=True)
    with warnings.catch_warnings(record=True) as caught, threadpool_limits(limits=1):
        warnings.simplefilter('always')
        search.fit(x, y)
    after = {path.name: sha256(path) for path in protected}
    if before != after:
        raise RuntimeError('Operational artifacts changed during the experiment; report not written.')
    summary = summarize_search(search)
    report = {
        'experiment': 'Friday Random Forest training-only GridSearchCV',
        'created_at_utc': datetime.now(timezone.utc).isoformat(),
        'reference_run_id': bundle['metadata']['run_id'],
        'versions': {'python': platform.python_version(), 'sklearn': sklearn.__version__,
                     'numpy': np.__version__, 'pandas': pd.__version__},
        'code_sha256': {'engine.py': sha256(ROOT / 'engine.py'), 'research/rf_search.py': sha256(__file__)},
        'source': {'revision': manifest['revision'], 'mirror': manifest['mirror'], 'files': [entries[name] for name in FRIDAY_FILES], 'scanned_rows': scanned},
        'protocol': {**protocol, 'outer_split_matches_saved_run': True, 'seed': engine.SEED,
                     'cv': 'StratifiedKFold(3, shuffle=True, random_state=42)', 'folds': fold_metadata,
                     'cohort_note': 'Historical sampling, duplicate/conflict and rare-class cleanup precede the outer split. This is the previously inspected random-row benchmark, not an independent evaluation.',
                     'preprocessing': ['fold-training median imputation; keep empty features as zero', 'fold-training zero-variance removal', 'signed log transform'],
                     'outer_validation_scored': False, 'outer_test_scored': False},
        'configuration': {'grid': RF_GRID, 'candidate_count': len(ParameterGrid(RF_GRID)), 'cv_fit_count': 24,
                          'refit_count': 1, 'total_fit_count': 25, 'workers': 1, 'thread_limit': 1,
                          'selection_metric': 'macro_f1', 'tie_rule': 'First candidate in sklearn ParameterGrid order at an exact maximum.',
                          'rf_fixed_params': {key: value for key, value in search.estimator.named_steps['rf'].get_params().items() if 'rf__' + key not in RF_GRID}},
        'search': summary,
        'warnings': [str(item.message).replace(str(ROOT), '<project>') for item in caught],
        'seconds': round(time.perf_counter() - started, 3),
        'operational_artifacts': {'before': before, 'after': after, 'unchanged': True},
        'limitations': ['CV selection scores are not final test accuracy or evidence of deployment improvement.',
                        'Random folds share Friday capture conditions; no group-aware or new-day claim.',
                        'Only Random Forest is searched here; XGBoost, validation comparison and model promotion remain pending.',
                        'Best estimator is refitted on outer training in memory and is not saved as the application model.'],
    }
    write_report(report, output)
    print(json.dumps({'report': output.relative_to(ROOT).as_posix(), 'best_params': search.best_params_,
                      'best_cv_macro_f1': summary['best']['mean']['macro_f1'],
                      'baseline_cv_macro_f1': summary['baseline']['mean']['macro_f1'],
                      'operational_artifacts_unchanged': True}), flush=True)


if __name__ == '__main__':
    main()
