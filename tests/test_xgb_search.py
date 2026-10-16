"""Synthetic checks for fold-local XGBoost encoding, weights, and CV reports."""
import io
import json
import sys
import tempfile
import unittest
import warnings
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import GridSearchCV, ParameterGrid
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import engine
from research import rf_search, xgb_search


def tiny_features(rows):
    values = np.arange(rows, dtype=float)
    return pd.DataFrame({'duration': values, 'packets': values % 5, 'bytes': values ** 2})


def balanced_weights(labels):
    labels = np.asarray(labels)
    _, inverse, counts = np.unique(labels, return_inverse=True, return_counts=True)
    return len(labels) / (len(counts) * counts[inverse])


def imbalanced_frame():
    frame = tiny_features(247)
    frame['Source IP'] = '192.0.2.1'
    frame['Timestamp'] = np.arange(len(frame))
    frame['Label'] = ['BENIGN'] * 145 + ['DDoS'] * 67 + ['PortScan'] * 35
    return frame


class XGBoostSearchTests(unittest.TestCase):
    def test_wrapper_is_cloneable_and_fitted_state_does_not_survive_clone(self):
        defaults = {'n_estimators': 100, 'max_depth': 5, 'learning_rate': .09,
                    'subsample': .85, 'colsample_bytree': .85, 'tree_method': 'hist',
                    'n_jobs': 1, 'random_state': 42}
        classifier = xgb_search.BalancedLabelXGBClassifier()
        for name, value in defaults.items():
            self.assertEqual(classifier.get_params()[name], value)
        classifier.set_params(n_estimators=2, max_depth=2)
        labels = np.array(['BENIGN'] * 9 + ['DDoS'] * 9)
        classifier.fit(tiny_features(len(labels)), labels)
        fresh = clone(classifier)
        self.assertEqual(fresh.get_params(), classifier.get_params())
        for name in ['encoder_', 'model_', 'classes_', 'n_features_in_']:
            self.assertTrue(hasattr(classifier, name))
            self.assertFalse(hasattr(fresh, name))

    def test_binary_and_multiclass_predictions_preserve_label_probability_mapping(self):
        for labels in [np.array(['DDoS'] * 9 + ['BENIGN'] * 9),
                       np.array(['BENIGN'] * 9 + ['AA_ATTACK'] * 9),
                       np.array(['PortScan'] * 9 + ['BENIGN'] * 9 + ['DDoS'] * 9),
                       np.array(['PortScan'] * 9 + ['AA_ATTACK'] * 9 + ['BENIGN'] * 9)]:
            with self.subTest(classes=np.unique(labels).tolist()):
                x = tiny_features(len(labels))
                classifier = xgb_search.BalancedLabelXGBClassifier(n_estimators=2, max_depth=2)
                classifier.fit(x, labels)
                np.testing.assert_array_equal(classifier.classes_, np.unique(labels))
                np.testing.assert_array_equal(classifier.encoder_.classes_, classifier.classes_)
                np.testing.assert_array_equal(classifier.model_.classes_, np.arange(len(classifier.classes_)))
                predicted = classifier.predict(x)
                probabilities = classifier.predict_proba(x)
                self.assertEqual(probabilities.shape, (len(x), len(classifier.classes_)))
                self.assertTrue(set(predicted).issubset(set(labels)))
                np.testing.assert_allclose(probabilities.sum(axis=1), np.ones(len(x)), rtol=1e-6)
                np.testing.assert_allclose(probabilities, classifier.model_.predict_proba(x))
                expected_labels = classifier.encoder_.inverse_transform(classifier.model_.predict(x).astype(int))
                np.testing.assert_array_equal(predicted, expected_labels)
                np.testing.assert_array_equal(predicted, classifier.classes_[np.argmax(probabilities, axis=1)])
                self.assertEqual(classifier.n_features_in_, x.shape[1])

    def test_one_class_is_rejected_before_child_model_fit(self):
        classifier = xgb_search.BalancedLabelXGBClassifier(n_estimators=2)
        with patch.object(XGBClassifier, 'fit') as child_fit:
            with self.assertRaisesRegex(ValueError, 'at least two classes'):
                classifier.fit(tiny_features(6), np.array(['BENIGN'] * 6))
            child_fit.assert_not_called()
        self.assertFalse(hasattr(classifier, 'model_'))

    def test_rf_protocol_preflight_rejects_changed_versions_and_source_hashes(self):
        reference = json.loads(xgb_search.RF_REFERENCE.read_text(encoding='utf-8'))
        protocol = deepcopy(reference['protocol'])
        folds = deepcopy(protocol['folds'])
        run_id = reference['reference_run_id']
        xgb_search.verify_rf_protocol(reference, protocol, folds, run_id)
        for name in ['python', 'sklearn', 'numpy', 'pandas']:
            changed = deepcopy(reference)
            changed['versions'][name] += '-changed'
            with self.subTest(version=name), self.assertRaisesRegex(ValueError, 'Library versions differ'):
                xgb_search.verify_rf_protocol(changed, protocol, folds, run_id)
        for name in ['engine.py', 'research/rf_search.py']:
            changed = deepcopy(reference)
            changed['code_sha256'][name] = '0' * 64
            with self.subTest(source=name), self.assertRaisesRegex(ValueError, 'code differs'):
                xgb_search.verify_rf_protocol(changed, protocol, folds, run_id)
        changed_protocol = deepcopy(protocol)
        changed_protocol['training_data_sha256'] = '0' * 64
        changed_folds = deepcopy(folds)
        changed_folds[0]['train_rows'] += 1
        for current_protocol, current_folds, current_run in [
                (changed_protocol, folds, run_id),
                (protocol, changed_folds, run_id),
                (protocol, folds, 'different-run')]:
            with self.subTest(run=current_run), self.assertRaisesRegex(ValueError, 'Training data or folds differ'):
                xgb_search.verify_rf_protocol(reference, current_protocol, current_folds, current_run)

    def test_each_wrapper_fit_recomputes_weights_from_its_own_labels(self):
        recorded = []
        original_fit = XGBClassifier.fit

        def capture_fit(model, x, encoded_y, **kwargs):
            recorded.append((np.asarray(encoded_y).copy(), np.asarray(kwargs['sample_weight']).copy(), set(kwargs)))
            return original_fit(model, x, encoded_y, **kwargs)

        classifier = xgb_search.BalancedLabelXGBClassifier(n_estimators=2, max_depth=2)
        label_sets = [np.array(['BENIGN'] * 6 + ['DDoS'] * 3),
                      np.array(['BENIGN'] * 3 + ['DDoS'] * 6)]
        with patch.object(XGBClassifier, 'fit', new=capture_fit):
            for labels in label_sets:
                classifier.fit(tiny_features(len(labels)), labels)
        self.assertEqual(len(recorded), 2)
        for labels, (encoded, weights, kwargs) in zip(label_sets, recorded):
            self.assertTrue(np.issubdtype(encoded.dtype, np.integer))
            np.testing.assert_array_equal(encoded, np.searchsorted(np.unique(labels), labels))
            np.testing.assert_allclose(weights, balanced_weights(labels))
            self.assertNotIn('eval_set', kwargs)
        self.assertFalse(np.array_equal(recorded[0][1], recorded[1][1]))

    def test_all_cv_and_refit_rows_labels_and_weights_are_training_only(self):
        frame = imbalanced_frame()
        train_x, train_y, _ = rf_search.training_partition(frame)
        folds, _ = rf_search.cv_folds(train_x, train_y)
        grid = {'xgb__n_estimators': [2], 'xgb__max_depth': [2],
                'xgb__learning_rate': [.1], 'xgb__subsample': [1.]}
        search = xgb_search.build_search(folds, param_grid=grid).set_params(verbose=0, error_score='raise')
        imputer_rows, child_fits = [], []
        original_imputer_fit, original_child_fit = SimpleImputer.fit, XGBClassifier.fit

        def capture_imputer(imputer, x, y=None, **kwargs):
            imputer_rows.append(x.index.to_numpy().copy())
            return original_imputer_fit(imputer, x, y, **kwargs)

        def capture_child(model, x, encoded_y, **kwargs):
            child_fits.append((np.asarray(encoded_y).copy(), np.asarray(kwargs['sample_weight']).copy(), set(kwargs)))
            return original_child_fit(model, x, encoded_y, **kwargs)

        with patch.object(SimpleImputer, 'fit', new=capture_imputer), patch.object(XGBClassifier, 'fit', new=capture_child):
            search.fit(train_x, train_y)
        expected_positions = [rows for rows, _ in folds] + [np.arange(len(train_x))]
        self.assertEqual(len(imputer_rows), 4)
        self.assertEqual(len(child_fits), 4)
        _, all_y, _, _ = engine.prepare_data(engine.normalize(frame))
        outer = rf_search.outer_indices(all_y)
        held_out = set(outer['validation']) | set(outer['test'])
        for positions, rows, (encoded, weights, kwargs) in zip(expected_positions, imputer_rows, child_fits):
            labels = train_y.iloc[positions].to_numpy()
            np.testing.assert_array_equal(rows, train_x.iloc[positions].index.to_numpy())
            self.assertFalse(set(rows) & held_out)
            np.testing.assert_array_equal(encoded, np.searchsorted(np.unique(labels), labels))
            np.testing.assert_allclose(weights, balanced_weights(labels))
            self.assertNotIn('eval_set', kwargs)
        self.assertGreater(len({tuple(np.round(weights, 8)) for _, weights, _ in child_fits}), 1)
        self.assertTrue(all(np.isfinite(values).all() for key, values in search.cv_results_.items() if key.startswith('mean_test_')))

    def test_nine_declared_candidates_include_a_separate_reference_baseline(self):
        proposals = list(ParameterGrid(xgb_search.XGB_GRID))
        candidates = list(ParameterGrid(xgb_search.SEARCH_SPACE))
        self.assertEqual(len(proposals), 8)
        self.assertEqual(len(candidates), 9)
        self.assertEqual(xgb_search.BASELINE, {'xgb__max_depth': 5, 'xgb__learning_rate': .09, 'xgb__subsample': .85})
        self.assertNotIn(xgb_search.BASELINE, proposals)
        self.assertEqual(candidates.count(xgb_search.BASELINE), 1)
        self.assertTrue(all(key.startswith('xgb__') for key in xgb_search.XGB_GRID))
        labels = pd.Series(['BENIGN'] * 6 + ['DDoS'] * 6)
        folds, _ = rf_search.cv_folds(tiny_features(len(labels)), labels)
        search = xgb_search.build_search(folds)
        self.assertIsInstance(search, GridSearchCV)
        self.assertEqual(search.param_grid, xgb_search.SEARCH_SPACE)
        self.assertEqual(search.refit, 'macro_f1')
        self.assertEqual(search.n_jobs, 1)
        self.assertEqual(search.estimator.named_steps['xgb'].n_jobs, 1)
        self.assertEqual([name for name, _ in search.estimator.steps], ['imputer', 'variance', 'signed_log', 'xgb'])

    def test_scorers_accept_string_labels_and_negate_benign_false_alarm_rate(self):
        x = tiny_features(12)
        labels = np.array(['BENIGN'] * 6 + ['DDoS'] * 6)
        folds, _ = rf_search.cv_folds(x, labels)
        search = xgb_search.build_search(folds)
        self.assertEqual(set(search.scoring), {'macro_f1', 'attack_recall', 'neg_false_alarm_rate'})
        classifier = DummyClassifier(strategy='constant', constant='DDoS').fit(x, labels)
        scores = {name: scorer(classifier, x, labels) for name, scorer in search.scoring.items()}
        self.assertAlmostEqual(scores['macro_f1'], 1 / 3)
        self.assertEqual(scores['attack_recall'], 1.)
        self.assertEqual(scores['neg_false_alarm_rate'], -1.)
        self.assertTrue(all(np.isfinite(score) for score in scores.values()))

    def test_invalid_native_candidate_is_null_in_strict_json_and_cannot_win(self):
        x = tiny_features(18)
        labels = np.array(['BENIGN'] * 9 + ['DDoS'] * 9)
        folds, _ = rf_search.cv_folds(x, labels)
        grid = {'xgb__n_estimators': [2], 'xgb__max_depth': [2],
                'xgb__learning_rate': [.1], 'xgb__subsample': [1., 1.5]}
        search = xgb_search.build_search(folds, param_grid=grid).set_params(verbose=0)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            search.fit(x, labels)
        self.assertTrue(any('failed' in str(warning.message) for warning in caught))
        summary = xgb_search.summarize_search(search)
        self.assertEqual(len(summary['candidates']), 2)
        failed = next(candidate for candidate in summary['candidates'] if candidate['params']['xgb__subsample'] > 1)
        self.assertEqual(failed['status'], 'failed')
        self.assertEqual(failed['role'], 'custom')
        self.assertTrue(all(value is None for value in failed['mean'].values()))
        self.assertTrue(all(value is None for value in failed['std'].values()))
        for fold in failed['fold_scores']:
            self.assertEqual({name: value for name, value in fold.items() if name != 'fold'},
                             {'macro_f1': None, 'attack_recall': None, 'false_alarm_rate': None})
        self.assertEqual(summary['best']['status'], 'ok')
        self.assertEqual(summary['best']['params']['xgb__subsample'], 1.)
        self.assertIsNone(summary['baseline'])
        self.assertIsNone(summary['best_proposed'])
        self.assertIsNone(summary['cv_macro_f1_delta_from_baseline'])
        self.assertIsNone(summary['proposal_cv_macro_f1_delta_from_baseline'])
        for value in summary['best']['mean'].values():
            self.assertGreaterEqual(value, 0)
            self.assertLessEqual(value, 1)
        self.assertEqual(json.loads(json.dumps(summary, allow_nan=False)), summary)

    def test_summary_distinguishes_proposal_from_reference_baseline(self):
        x = tiny_features(18)
        labels = np.array(['BENIGN'] * 9 + ['DDoS'] * 9)
        folds, _ = rf_search.cv_folds(x, labels)
        proposal = {'xgb__max_depth': 3, 'xgb__learning_rate': .05, 'xgb__subsample': .8}
        grid = [{name: [value] for name, value in parameters.items()}
                for parameters in [proposal, xgb_search.BASELINE]]
        search = xgb_search.build_search(folds, param_grid=grid).set_params(verbose=0, error_score='raise')
        search.estimator.set_params(xgb__n_estimators=2)
        search.fit(x, labels)
        summary = xgb_search.summarize_search(search)
        self.assertEqual(summary['baseline']['role'], 'reference_baseline')
        self.assertEqual(summary['baseline']['params'], xgb_search.BASELINE)
        self.assertEqual(summary['best_proposed']['role'], 'proposal_grid')
        self.assertEqual(summary['best_proposed']['params'], proposal)
        baseline_score = summary['baseline']['mean']['macro_f1']
        self.assertAlmostEqual(summary['cv_macro_f1_delta_from_baseline'], summary['best']['mean']['macro_f1'] - baseline_score)
        self.assertAlmostEqual(summary['proposal_cv_macro_f1_delta_from_baseline'], summary['best_proposed']['mean']['macro_f1'] - baseline_score)
        self.assertEqual(json.loads(json.dumps(summary, allow_nan=False)), summary)


    def test_report_output_is_exclusive_json_and_cli_rejects_artifacts_before_loading(self):
        with tempfile.TemporaryDirectory(prefix='xgb-search-test-') as directory:
            allowed = Path(directory) / 'research/results'
            path = allowed / 'report.json'
            report = {'experiment': 'synthetic XGBoost', 'failed_score': None}
            with patch.object(xgb_search.rf_search, 'RESULTS', allowed):
                xgb_search.rf_search.write_report(report, path)
                self.assertEqual(json.loads(path.read_text(encoding='utf-8')), report)
                with self.assertRaises(FileExistsError):
                    xgb_search.rf_search.write_report({'replacement': True}, path)
                self.assertEqual(json.loads(path.read_text(encoding='utf-8')), report)
                for invalid in [ROOT / 'artifacts/metrics.json', ROOT / 'artifacts/model.joblib',
                                allowed / '../../artifacts/report.json', allowed / 'report.txt']:
                    with self.subTest(path=invalid), self.assertRaises(ValueError):
                        xgb_search.rf_search.write_report(report, invalid)
                self.assertFalse((Path(directory) / 'artifacts/report.json').exists())
        arguments = ['xgb_search', '--output', str(ROOT / 'artifacts/metrics.json')]
        with patch.object(sys, 'argv', arguments), patch('sys.stderr', new_callable=io.StringIO), \
                patch.object(xgb_search.joblib, 'load') as model_load, \
                patch.object(xgb_search.engine, 'load_data') as data_load:
            with self.assertRaises(SystemExit) as error:
                xgb_search.main()
            self.assertEqual(error.exception.code, 2)
            model_load.assert_not_called()
            data_load.assert_not_called()


if __name__ == '__main__':
    unittest.main()
