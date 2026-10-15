"""Small, synthetic checks for the isolated Random Forest CV experiment."""
import json
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import GridSearchCV, ParameterGrid, cross_validate, train_test_split

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import engine
from research import rf_search


def synthetic_frame(rows=240):
    values = np.arange(rows, dtype=float)
    return pd.DataFrame({
        ' Flow Duration ': values,
        'Total Fwd Packets': values % 13,
        'Total Backward Packets': (values * 7) % 19,
        'Source IP': ['192.0.2.1'] * rows,
        'Timestamp': values,
        ' Label ': [' benign '] * (rows // 2) + ['DDoS'] * (rows - rows // 2),
    })


class RandomForestSearchTests(unittest.TestCase):
    def test_outer_split_is_deterministic_disjoint_and_matches_existing_experiment(self):
        y = pd.Series(['BENIGN'] * 120 + ['DDoS'] * 90 + ['PortScan'] * 30)
        train, rest = train_test_split(np.arange(len(y)), test_size=.4,
                                      stratify=y, random_state=42)
        validation, test = train_test_split(rest, test_size=.5,
                                           stratify=y.iloc[rest], random_state=42)
        expected = {'train': train, 'validation': validation, 'test': np.sort(test)}
        actual = rf_search.outer_indices(y)
        again = rf_search.outer_indices(y)
        for name in expected:
            np.testing.assert_array_equal(actual[name], expected[name])
            np.testing.assert_array_equal(again[name], actual[name])
        partitions = [set(actual[name]) for name in expected]
        self.assertFalse(partitions[0] & partitions[1])
        self.assertFalse(partitions[0] & partitions[2])
        self.assertFalse(partitions[1] & partitions[2])
        self.assertEqual(set.union(*partitions), set(range(len(y))))

    def test_training_partition_returns_only_legacy_training_rows(self):
        frame = synthetic_frame()
        x, y, _, _ = engine.prepare_data(engine.normalize(frame))
        indices = rf_search.outer_indices(y)
        train_x, train_y, protocol = rf_search.training_partition(frame)
        self.assertEqual(train_x.columns.tolist(), x.columns.tolist())
        np.testing.assert_array_equal(np.asarray(train_x), x.iloc[indices['train']].to_numpy())
        np.testing.assert_array_equal(np.asarray(train_y), y.iloc[indices['train']].to_numpy())
        self.assertNotIn('Source IP', train_x.columns)
        self.assertNotIn('Timestamp', train_x.columns)
        self.assertEqual(protocol['outer_rows'], {name: len(rows) for name, rows in indices.items()})
        self.assertIn('class_counts', protocol)
        self.assertEqual(len(train_x), 144)
        held_out_ids = set(x.iloc[np.concatenate([indices['validation'], indices['test']])]['Flow Duration'])
        self.assertFalse(set(train_x['Flow Duration']) & held_out_ids)

    def test_fold_preprocessing_fits_training_medians_and_variance_only(self):
        y = pd.Series(['BENIGN'] * 9 + ['DDoS'] * 9)
        x = pd.DataFrame({'median': np.arange(18, dtype=float),
                          'varying': np.arange(18, dtype=float) % 5,
                          'heldout_only': np.zeros(18)})
        folds, _ = rf_search.cv_folds(x, y)
        train, valid = folds[0]
        x.loc[valid, 'median'] = 1e12
        x.loc[valid, 'heldout_only'] = 1e12
        x.loc[train[::3], 'median'] = np.nan
        pipeline = rf_search.build_pipeline().set_params(rf__n_estimators=2)
        result = cross_validate(pipeline, x, y, cv=folds, scoring='f1_macro',
                                return_estimator=True, error_score='raise', n_jobs=1)
        for (fold_train, _), estimator in zip(folds, result['estimator']):
            imputer = next(step for _, step in estimator.steps if isinstance(step, SimpleImputer))
            np.testing.assert_allclose(imputer.statistics_, x.iloc[fold_train].median().to_numpy())
            selector = next(step for _, step in estimator.steps if hasattr(step, 'get_support'))
            imputed_train = imputer.transform(x.iloc[fold_train])
            np.testing.assert_array_equal(selector.get_support(), np.var(imputed_train, axis=0) > 0)
        fitted = result['estimator'][0]
        self.assertFalse(fitted.named_steps['variance'].get_support()[-1])
        before = fitted[:-1].transform(x.iloc[train]).copy()
        x.loc[valid, 'median'] = -1e15
        x.loc[valid, 'heldout_only'] = -1e15
        np.testing.assert_array_equal(fitted[:-1].transform(x.iloc[train]), before)
        fresh = clone(fitted)
        self.assertFalse(any(hasattr(step, 'statistics_') for _, step in fresh.steps))
        self.assertFalse(any(hasattr(step, 'variances_') for _, step in fresh.steps))

    def test_cv_rejects_rare_or_missing_classes_before_model_fit(self):
        cases = [
            ['BENIGN'] * 6 + ['DDoS'] * 2,
            ['BENIGN'] * 6,
            ['DDoS'] * 6 + ['PortScan'] * 6,
        ]
        with patch.object(RandomForestClassifier, 'fit') as fit:
            for labels in cases:
                with self.subTest(labels=labels):
                    x = pd.DataFrame({'value': np.arange(len(labels), dtype=float)})
                    with self.assertRaises(ValueError):
                        rf_search.cv_folds(x, pd.Series(labels))
            fit.assert_not_called()

    def test_eight_configurations_include_existing_baseline_and_explicit_scoring(self):
        configurations = list(ParameterGrid(rf_search.RF_GRID))
        self.assertEqual(len(configurations), 8)
        self.assertEqual(rf_search.BASELINE, {'rf__n_estimators': 120, 'rf__max_depth': 16,
                                             'rf__min_samples_leaf': 2})
        self.assertIn(rf_search.BASELINE, configurations)
        self.assertTrue(all(key.startswith('rf__') for key in rf_search.RF_GRID))
        y = pd.Series(['BENIGN'] * 6 + ['DDoS'] * 6)
        x = pd.DataFrame({'value': np.arange(12, dtype=float)})
        folds, metadata = rf_search.cv_folds(x, y)
        self.assertEqual(len(folds), 3)
        self.assertTrue(metadata)
        search = rf_search.build_search(folds)
        self.assertIsInstance(search, GridSearchCV)
        self.assertEqual(search.refit, 'macro_f1')
        self.assertEqual(set(search.scoring), {'macro_f1', 'attack_recall', 'neg_false_alarm_rate'})
        self.assertEqual(search.n_jobs, 1)


    def test_search_fit_rows_exclude_both_reserved_outer_partitions(self):
        frame = synthetic_frame()
        train_x, train_y, _ = rf_search.training_partition(frame)
        folds, _ = rf_search.cv_folds(train_x, train_y)
        search = rf_search.build_search(folds, param_grid={
            'rf__n_estimators': [2], 'rf__max_depth': [2], 'rf__min_samples_leaf': [1],
        }).set_params(verbose=0, error_score='raise')
        fitted_indices = []
        original_fit = SimpleImputer.fit

        def capture_fit(imputer, fold_x, y=None, **kwargs):
            fitted_indices.append(fold_x.index.to_numpy().copy())
            return original_fit(imputer, fold_x, y, **kwargs)

        with patch.object(SimpleImputer, 'fit', new=capture_fit):
            search.fit(train_x, train_y)
        expected = [train_x.iloc[rows].index.to_numpy() for rows, _ in folds]
        expected.append(train_x.index.to_numpy())
        self.assertEqual(len(fitted_indices), 4)
        _, all_y, _, _ = engine.prepare_data(engine.normalize(frame))
        outer = rf_search.outer_indices(all_y)
        reserved = set(outer['validation']) | set(outer['test'])
        for actual, allowed in zip(fitted_indices, expected):
            np.testing.assert_array_equal(actual, allowed)
            self.assertFalse(set(actual) & reserved)

    def test_failed_candidate_is_null_in_strict_json_and_cannot_win(self):
        x = pd.DataFrame({'duration': np.arange(18, dtype=float),
                          'packets': np.arange(18, dtype=float) % 5,
                          'bytes': np.arange(18, dtype=float) ** 2})
        y = pd.Series(['BENIGN'] * 9 + ['DDoS'] * 9)
        folds, _ = rf_search.cv_folds(x, y)
        grid = {'rf__n_estimators': [2], 'rf__max_depth': [2, 0], 'rf__min_samples_leaf': [1]}
        search = rf_search.build_search(folds, param_grid=grid)
        search.set_params(verbose=0)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            search.fit(x, y)
        self.assertTrue(any('failed' in str(item.message) for item in caught))
        summary = rf_search.summarize_search(search)
        self.assertEqual(len(summary['candidates']), 2)
        failed = next(candidate for candidate in summary['candidates'] if candidate['params']['rf__max_depth'] == 0)
        self.assertEqual(failed['status'], 'failed')
        self.assertTrue(all(score is None for score in failed['mean'].values()))
        self.assertTrue(all(score is None for score in failed['std'].values()))
        for fold in failed['fold_scores']:
            self.assertEqual({name: value for name, value in fold.items() if name != 'fold'},
                             {'macro_f1': None, 'attack_recall': None, 'false_alarm_rate': None})
        self.assertEqual(summary['best']['status'], 'ok')
        self.assertEqual(summary['best']['params']['rf__max_depth'], 2)
        self.assertIsNone(summary['baseline'])
        self.assertIsNone(summary['cv_macro_f1_delta_from_baseline'])
        for value in summary['best']['mean'].values():
            self.assertGreaterEqual(value, 0)
            self.assertLessEqual(value, 1)
        encoded = json.dumps(summary, allow_nan=False)
        self.assertEqual(json.loads(encoded), summary)

    def test_report_output_is_new_json_beneath_research_results_only(self):
        with tempfile.TemporaryDirectory(prefix='rf-search-test-') as directory:
            allowed = Path(directory) / 'research/results'
            report_path = allowed / 'report.json'
            report = {'cv_macro_f1': .5, 'failed_score': None}
            with patch.object(rf_search, 'RESULTS', allowed):
                rf_search.write_report(report, report_path)
                self.assertEqual(json.loads(report_path.read_text(encoding='utf-8')), report)
                with self.assertRaises(FileExistsError):
                    rf_search.write_report({'replacement': True}, report_path)
                self.assertEqual(json.loads(report_path.read_text(encoding='utf-8')), report)
                for path in [ROOT / 'artifacts/model.joblib', ROOT / 'artifacts/metrics.json',
                             allowed / '../../artifacts/report.json', allowed / 'report.txt']:
                    with self.subTest(path=path), self.assertRaises(ValueError):
                        rf_search.write_report(report, path)
                self.assertFalse((Path(directory) / 'artifacts/report.json').exists())
                with self.assertRaises(ValueError):
                    rf_search.write_report({'score': float('nan')}, allowed / 'invalid.json')
                self.assertFalse((allowed / 'invalid.json').exists())


if __name__ == '__main__':
    unittest.main()
