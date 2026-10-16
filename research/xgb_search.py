"""Bounded training-only XGBoost search with fold-local label and class weights."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import time
import warnings

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.metrics import make_scorer
from sklearn.model_selection import GridSearchCV, ParameterGrid
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight
from sklearn.utils.multiclass import check_classification_targets
from sklearn.utils.validation import check_is_fitted, validate_data
from threadpoolctl import threadpool_limits
import xgboost
from xgboost import XGBClassifier

import engine
from research import rf_search

ROOT = rf_search.ROOT
RF_REFERENCE = ROOT / 'research/results/rf-gridsearch-2026-10-15-verified.json'
XGB_GRID = {'xgb__max_depth': [3, 5], 'xgb__learning_rate': [.05, .10], 'xgb__subsample': [.80, 1.00]}
BASELINE = {'xgb__max_depth': 5, 'xgb__learning_rate': .09, 'xgb__subsample': .85}
SEARCH_SPACE = [XGB_GRID, {key: [value] for key, value in BASELINE.items()}]


class BalancedLabelXGBClassifier(ClassifierMixin, BaseEstimator):
    """Encode labels and balance class weights using only the rows in this fit."""

    def __init__(self, n_estimators=100, max_depth=5, learning_rate=.09, subsample=.85,
                 colsample_bytree=.85, tree_method='hist', n_jobs=1, random_state=engine.SEED):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.subsample = subsample
        self.colsample_bytree = colsample_bytree
        self.tree_method = tree_method
        self.n_jobs = n_jobs
        self.random_state = random_state

    def fit(self, X, y):
        X, y = validate_data(self, X, y, reset=True)
        check_classification_targets(y)
        encoder = LabelEncoder().fit(y)
        if len(encoder.classes_) < 2:
            raise ValueError('XGBoost classification needs at least two classes.')
        encoded = encoder.transform(y)
        model = XGBClassifier(**self.get_params())
        # Passing weights computed outside GridSearchCV would include fold-held-out labels.
        model.fit(X, encoded, sample_weight=compute_sample_weight('balanced', encoded))
        self.encoder_, self.model_ = encoder, model
        self.classes_ = encoder.classes_.copy()
        return self

    def predict(self, X):
        check_is_fitted(self, ['model_', 'encoder_'])
        values = self.model_.predict(validate_data(self, X, reset=False)).astype(int)
        return self.encoder_.inverse_transform(values)

    def predict_proba(self, X):
        check_is_fitted(self, ['model_', 'encoder_'])
        return self.model_.predict_proba(validate_data(self, X, reset=False))


def build_pipeline():
    # Reuse the unchanged RF preprocessing definition, not its fitted statistics.
    return Pipeline(rf_search.build_pipeline().steps[:-1] + [('xgb', BalancedLabelXGBClassifier())])


def build_search(folds, param_grid=None):
    return GridSearchCV(
        build_pipeline(), SEARCH_SPACE if param_grid is None else param_grid,
        scoring={'macro_f1': make_scorer(rf_search.macro_f1),
                 'attack_recall': make_scorer(rf_search.attack_recall),
                 'neg_false_alarm_rate': make_scorer(rf_search.false_alarm_rate, greater_is_better=False)},
        refit='macro_f1', cv=folds, n_jobs=1, pre_dispatch=1, error_score=np.nan,
        return_train_score=False, verbose=2,
    )


def summarize_search(search):
    result, candidates = search.cv_results_, []
    proposed = list(ParameterGrid(XGB_GRID))
    metrics = [('macro_f1', 'macro_f1', 1), ('attack_recall', 'attack_recall', 1),
               ('false_alarm_rate', 'neg_false_alarm_rate', -1)]
    for index, params in enumerate(result['params']):
        folds = [{'fold': fold + 1, **{
            name: rf_search.finite(sign * result[f'split{fold}_test_{key}'][index]) for name, key, sign in metrics
        }} for fold in range(search.n_splits_)]
        candidates.append({
            'params': params,
            'role': 'reference_baseline' if params == BASELINE else ('proposal_grid' if params in proposed else 'custom'),
            'status': 'ok' if all(f[name] is not None for f in folds for name, _, _ in metrics) else 'failed',
            'rank_macro_f1': int(result['rank_test_macro_f1'][index]), 'fold_scores': folds,
            'mean': {name: rf_search.finite(sign * result[f'mean_test_{key}'][index]) for name, key, sign in metrics},
            'std': {name: rf_search.finite(result[f'std_test_{key}'][index]) for name, key, _ in metrics},
            'mean_fit_seconds': rf_search.finite(result['mean_fit_time'][index]),
            'std_fit_seconds': rf_search.finite(result['std_fit_time'][index]),
            'mean_score_seconds': rf_search.finite(result['mean_score_time'][index]),
        })
    best = candidates[search.best_index_]
    if best['status'] != 'ok':
        raise ValueError('Selected candidate has incomplete scores; report not written.')
    baseline = next((candidate for candidate in candidates if candidate['role'] == 'reference_baseline'), None)
    proposed_ok = [candidate for candidate in candidates if candidate['role'] == 'proposal_grid' and candidate['status'] == 'ok']
    best_proposed = max(proposed_ok, key=lambda candidate: candidate['mean']['macro_f1'], default=None)
    baseline_score = baseline['mean']['macro_f1'] if baseline else None
    return {'candidates': candidates, 'best': best, 'baseline': baseline, 'best_proposed': best_proposed,
            'cv_macro_f1_delta_from_baseline': best['mean']['macro_f1'] - baseline_score if baseline_score is not None else None,
            'proposal_cv_macro_f1_delta_from_baseline': best_proposed['mean']['macro_f1'] - baseline_score if best_proposed and baseline_score is not None else None,
            'refit_seconds': float(search.refit_time_),
            'refit_feature_count': int(search.best_estimator_.named_steps['variance'].get_support().sum())}


def verify_reference(frame, x, y, protocol, bundle):
    _, all_y, _, _ = engine.prepare_data(engine.normalize(frame))
    indices = rf_search.outer_indices(all_y)
    if any(indices[name].tolist() != bundle['split_indices'][name] for name in indices):
        raise ValueError('Reconstructed partitions differ from the saved run.')
    if x.index.tolist() != bundle['split_indices']['train']:
        raise ValueError('Training row order differs from the saved run.')
    if protocol['sampled_rows'] != bundle['metadata']['sampled_rows']:
        raise ValueError('Sample size differs from the saved run.')
    if x.columns[x.nunique(dropna=True) > 1].tolist() != bundle['features']:
        raise ValueError('Training features differ from the saved run.')
    native = bundle['xgb'].get_params()
    for key, value in BASELINE.items():
        if native[key.removeprefix('xgb__')] != value:
            raise ValueError('XGBoost reference settings differ from the saved model.')
    for key, value in {'n_estimators': 100, 'colsample_bytree': .85, 'tree_method': 'hist', 'random_state': engine.SEED}.items():
        if native[key] != value:
            raise ValueError('XGBoost fixed settings differ from the saved model.')


def verify_rf_protocol(reference, protocol, fold_metadata, run_id):
    versions = {'python': platform.python_version(), 'sklearn': sklearn.__version__,
                'numpy': np.__version__, 'pandas': pd.__version__}
    if any(reference['versions'].get(name) != value for name, value in versions.items()):
        raise ValueError('Library versions differ from the recorded RF split protocol.')
    for name in ('engine.py', 'research/rf_search.py'):
        if reference['code_sha256'].get(name) != rf_search.sha256(ROOT / name):
            raise ValueError('Split/preprocessing code differs from the recorded RF experiment.')
    if (reference['protocol']['training_data_sha256'] != protocol['training_data_sha256']
            or reference['protocol']['folds'] != fold_metadata
            or reference['reference_run_id'] != run_id):
        raise ValueError('Training data or folds differ from the recorded RF experiment.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=ROOT.parent / 'data')
    parser.add_argument('--output', type=Path, required=True, help='New .json file under research/results')
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(rf_search.RESULTS.resolve()) or output.suffix != '.json' or output.exists():
        parser.error('Choose a new .json file under research/results.')
    started = time.perf_counter()
    manifest = json.loads((ROOT / 'provenance/source.json').read_text(encoding='utf-8'))
    entries = {item['name']: item for item in manifest['files']}
    if set(entries) != set(rf_search.FRIDAY_FILES):
        raise ValueError('This experiment requires the declared three-file Friday subset.')
    paths = [args.data_dir / name for name in rf_search.FRIDAY_FILES]
    for path in paths:
        if rf_search.sha256(path) != entries[path.name]['sha256']:
            raise ValueError('Source checksum mismatch: ' + path.name)
    protected = [ROOT / 'artifacts' / name for name in ('model.joblib', 'metrics.json', 'predictions.csv')]
    before = {path.name: rf_search.sha256(path) for path in protected}
    bundle = joblib.load(protected[0])  # Only the application's locally generated trusted bundle.
    frame, scanned = engine.load_data(paths, limit=30000)
    x, y, protocol = rf_search.training_partition(frame)
    verify_reference(frame, x, y, protocol, bundle)
    del frame
    folds, fold_metadata = rf_search.cv_folds(x, y)
    reference = json.loads(RF_REFERENCE.read_text(encoding='utf-8'))
    verify_rf_protocol(reference, protocol, fold_metadata, bundle['metadata']['run_id'])
    search = build_search(folds)
    print(f'Training-only XGBoost: {len(x)} rows, 8 grid candidates plus 1 baseline, 3 folds, then one refit.', flush=True)
    with warnings.catch_warnings(record=True) as caught, threadpool_limits(limits=1):
        warnings.simplefilter('always')
        search.fit(x, y)
    after = {path.name: rf_search.sha256(path) for path in protected}
    if before != after:
        raise RuntimeError('Operational artifacts changed during this experiment; report not written.')
    summary = summarize_search(search)
    report = {
        'experiment': 'Friday XGBoost training-only GridSearchCV',
        'created_at_utc': datetime.now(timezone.utc).isoformat(), 'reference_run_id': bundle['metadata']['run_id'],
        'versions': {'python': platform.python_version(), 'sklearn': sklearn.__version__,
                     'xgboost': xgboost.__version__, 'numpy': np.__version__, 'pandas': pd.__version__},
        'code_sha256': {name: rf_search.sha256(ROOT / name) for name in ('engine.py', 'research/rf_search.py', 'research/xgb_search.py')},
        'source': {'revision': manifest['revision'], 'mirror': manifest['mirror'],
                   'files': [entries[name] for name in rf_search.FRIDAY_FILES], 'scanned_rows': scanned},
        'rf_protocol_reference': {'path': RF_REFERENCE.relative_to(ROOT).as_posix(), 'sha256': rf_search.sha256(RF_REFERENCE),
                                  'training_data_and_folds_match': True, 'splitter_code_and_versions_match': True},
        'protocol': {**protocol, 'outer_split_matches_saved_run': True, 'seed': engine.SEED,
                     'cv': 'StratifiedKFold(3, shuffle=True, random_state=42)', 'folds': fold_metadata,
                     'cohort_note': reference['protocol']['cohort_note'],
                     'preprocessing': reference['protocol']['preprocessing'],
                     'class_weights': 'Recomputed inside each estimator fit: n_fit_rows / (n_fit_classes * class_count_in_fit).',
                     'label_encoding': 'Fresh LabelEncoder inside each fit; predictions return original strings.',
                     'outer_validation_scored': False, 'outer_test_scored': False, 'early_stopping': False},
        'configuration': {'proposal_grid': XGB_GRID, 'reference_baseline': BASELINE,
                          'search_space': SEARCH_SPACE, 'proposal_candidate_count': 8, 'baseline_candidate_count': 1,
                          'candidate_count': len(ParameterGrid(SEARCH_SPACE)), 'cv_fit_count': 27,
                          'refit_count': 1, 'total_fit_count': 28, 'workers': 1, 'thread_limit': 1,
                          'selection_metric': 'macro_f1',
                          'tie_rule': 'First candidate in sklearn ParameterGrid order; proposal grid precedes baseline.',
                          'xgb_fixed_params': {key: value for key, value in search.estimator.named_steps['xgb'].get_params().items() if 'xgb__' + key not in XGB_GRID},
                          'refit_objective': search.best_estimator_.named_steps['xgb'].model_.objective},
        'search': summary, 'warnings': [str(item.message).replace(str(ROOT), '<project>') for item in caught],
        'seconds': round(time.perf_counter() - started, 3),
        'operational_artifacts': {'before': before, 'after': after, 'unchanged': True},
        'limitations': ['CV selection scores are not final-test accuracy or an unbiased improvement estimate.',
                        'Random folds share historical Friday capture conditions; no unseen-day or live-network claim.',
                        'The ninth candidate retrains the reference settings on CV folds; it is not the already fitted application model.',
                        'No outer validation/test scoring or model promotion. Only JSON is saved; the refitted winner stays in memory.'],
    }
    rf_search.write_report(report, output)
    print(json.dumps({'report': output.relative_to(ROOT).as_posix(), 'best_params': search.best_params_,
                      'best_cv_macro_f1': summary['best']['mean']['macro_f1'],
                      'baseline_cv_macro_f1': summary['baseline']['mean']['macro_f1'],
                      'cv_delta': summary['cv_macro_f1_delta_from_baseline'], 'operational_artifacts_unchanged': True}), flush=True)


if __name__ == '__main__':
    main()
