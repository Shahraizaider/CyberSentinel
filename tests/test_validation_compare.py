"""Synthetic checks for frozen settings, row boundaries and validation decisions."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import LabelEncoder

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import engine
from research import rf_search, validation_compare as comparison


def fixture():
    values = np.arange(240, dtype=float)
    frame = pd.DataFrame({'duration': values, 'packets': values % 13, 'bytes': values ** 2,
                          'Label': ['BENIGN'] * 120 + ['AA_ATTACK'] * 60 + ['PortScan'] * 60})
    x, y, _, _ = engine.prepare_data(frame)
    indices = rf_search.outer_indices(y)
    return frame, x, y, indices


def plan():
    return json.loads(comparison.PLAN.read_text(encoding='utf-8'))


def metrics(f1=.9, fp=2, fn=3):
    return {'macro_f1': f1, 'binary_alerts': {'fp': fp, 'fn': fn}}


class ValidationComparisonTests(unittest.TestCase):
    def test_plan_pins_both_recorded_winners_and_single_worker(self):
        declared = plan()
        references = comparison.check_plan(declared)
        candidates = comparison.build_candidates(declared)
        self.assertEqual(list(candidates), ['Random Forest', 'XGBoost'])
        for name, pipeline in candidates.items():
            prefix = 'rf' if name == 'Random Forest' else 'xgb'
            for key, value in references[name]['search']['best']['params'].items():
                self.assertEqual(pipeline.get_params()[key], value)
            self.assertEqual(pipeline.get_params()[prefix + '__n_jobs'], 1)
            self.assertFalse(hasattr(pipeline.named_steps['imputer'], 'statistics_'))

    def test_plan_rejects_version_report_code_parameter_and_rule_drift(self):
        original = plan()
        cases = []
        modified = deepcopy(original); modified['versions']['xgboost'] = 'changed'; cases.append(modified)
        modified = deepcopy(original); modified['code_sha256']['engine.py'] = '0' * 64; cases.append(modified)
        modified = deepcopy(original); modified['candidates']['XGBoost']['report_sha256'] = '0' * 64; cases.append(modified)
        modified = deepcopy(original); modified['candidates']['Random Forest']['params']['rf__max_depth'] = 2; cases.append(modified)
        modified = deepcopy(original); modified['candidates']['XGBoost']['fixed_params']['n_estimators'] = 2; cases.append(modified)
        modified = deepcopy(original); modified['selection_rule'] = 'accuracy_only'; cases.append(modified)
        modified = deepcopy(original); modified['automatic_promotion'] = True; cases.append(modified)
        modified = deepcopy(original); modified['anomaly_policy'] = 'retune'; cases.append(modified)
        for modified in cases:
            with self.subTest(modified=modified), self.assertRaises(ValueError):
                comparison.check_plan(modified)

    def test_validation_partition_matches_exact_saved_order_and_rejects_drift(self):
        frame, x, y, indices = fixture()
        bundle = {'split_indices': {key: rows.tolist() for key, rows in indices.items()}}
        vx, vy = comparison.validation_partition(frame, bundle)
        pd.testing.assert_frame_equal(vx, x.iloc[indices['validation']])
        pd.testing.assert_series_equal(vy, y.iloc[indices['validation']])
        bundle['split_indices']['test'] = bundle['split_indices']['test'][::-1]
        with self.assertRaises(ValueError):
            comparison.validation_partition(frame, bundle)

    def test_only_train_rows_fit_and_only_validation_rows_are_predicted(self):
        _, x, y, indices = fixture()
        train, valid = indices['train'], indices['validation']
        x['validation_only'] = 0.
        x.loc[valid, 'validation_only'] = 1e9
        x.loc[train[::4], 'bytes'] = np.nan
        x.loc[valid, 'bytes'] = -1e12
        candidates = comparison.build_candidates(plan())
        candidates['Random Forest'].set_params(rf__n_estimators=3)
        candidates['XGBoost'].set_params(xgb__n_estimators=2)
        fits, predictions = [], []
        original_fit = SimpleImputer.fit
        def capture_fit(imputer, data, labels=None, **kwargs):
            fits.append(data.index.tolist())
            return original_fit(imputer, data, labels, **kwargs)
        for candidate in candidates.values():
            original_predict = candidate.predict
            def capture_predict(data, predict=original_predict):
                predictions.append(data.index.tolist())
                return predict(data)
            candidate.predict = capture_predict
        def saved_predict(bundle, data):
            self.assertEqual(data.index.tolist(), valid.tolist())
            return {name: y.iloc[valid].to_numpy() for name in comparison.NAMES}
        with patch.object(SimpleImputer, 'fit', new=capture_fit), \
                patch.object(comparison, 'predict_saved', side_effect=saved_predict), \
                patch.object(engine, 'select_alert_policy', side_effect=AssertionError('Must not retune alerts')):
            saved, results = comparison.fit_and_compare(candidates, {}, x.iloc[train], y.iloc[train], x.iloc[valid], y.iloc[valid])
        self.assertEqual(fits, [train.tolist(), train.tolist()])
        self.assertEqual(predictions, [valid.tolist(), valid.tolist()])
        self.assertFalse(set(sum(fits + predictions, [])) & set(indices['test']))
        for candidate in candidates.values():
            np.testing.assert_allclose(candidate.named_steps['imputer'].statistics_, x.iloc[train].median().to_numpy())
            self.assertFalse(candidate.named_steps['variance'].get_support()[-1])
        self.assertEqual(set(saved), set(results))
        json.dumps({'saved': saved, 'results': results}, allow_nan=False)

    def test_saved_predictions_reuse_imputer_and_decode_original_labels(self):
        _, x, y, indices = fixture()
        features = ['bytes', 'duration']
        imputer = SimpleImputer().fit(x.iloc[indices['train']][features])
        encoder = LabelEncoder().fit(y)
        validation = x.iloc[indices['validation']]
        truth = y.iloc[indices['validation']].to_numpy()
        rf, xgb = Mock(), Mock()
        rf.predict.return_value = truth
        xgb.predict.return_value = encoder.transform(truth)
        bundle = {'features': features, 'imputer': imputer, 'encoder': encoder, 'rf': rf, 'xgb': xgb}
        before = imputer.statistics_.copy()
        actual = comparison.predict_saved(bundle, validation)
        expected_input = engine.signed_log(imputer.transform(validation[features]))
        for model in (rf, xgb):
            np.testing.assert_allclose(model.predict.call_args.args[0], expected_input)
            model.fit.assert_not_called()
        for name in comparison.NAMES:
            np.testing.assert_array_equal(actual[name], truth)
        np.testing.assert_array_equal(imputer.statistics_, before)

    def test_metrics_keep_multiclass_errors_separate_from_binary_misses(self):
        labels = ['AA_ATTACK', 'BENIGN', 'PortScan']
        y = ['AA_ATTACK', 'AA_ATTACK', 'BENIGN', 'BENIGN', 'PortScan', 'PortScan']
        predicted = ['AA_ATTACK', 'BENIGN', 'AA_ATTACK', 'BENIGN', 'AA_ATTACK', 'PortScan']
        result = comparison.score_predictions(y, predicted, labels)
        self.assertEqual(result['confusion_matrix']['counts'], [[1, 1, 0], [1, 1, 0], [1, 0, 1]])
        self.assertEqual(result['confusion_matrix']['labels'], labels)
        self.assertEqual(result['binary_alerts']['fp'], 1)
        self.assertEqual(result['binary_alerts']['fn'], 1)
        self.assertEqual(result['binary_alerts']['tp'], 3)
        self.assertEqual(result['binary_alerts']['tn'], 1)
        self.assertAlmostEqual(result['binary_alerts']['precision'], .75)
        self.assertEqual(result['binary_alerts']['recall'], .75)
        self.assertEqual(result['per_class']['PortScan']['recall'], .5)
        self.assertEqual(result['per_class']['AA_ATTACK']['support'], 2)
        for bad_y, bad_predictions in [(y[:-1], predicted), (y, ['unexpected'] * 6), (['BENIGN'] * 6, predicted)]:
            with self.assertRaises(ValueError):
                comparison.score_predictions(bad_y, bad_predictions, labels)

    def test_rejects_overlapping_misaligned_or_missing_class_rows_before_prediction(self):
        _, x, y, indices = fixture()
        tx, ty, vx, vy = x.iloc[indices['train']], y.iloc[indices['train']], x.iloc[indices['validation']], y.iloc[indices['validation']]
        cases = [(tx, ty, tx, ty), (tx, ty.iloc[::-1], vx, vy), (tx, ty, vx, pd.Series('BENIGN', index=vy.index))]
        with patch.object(comparison, 'predict_saved') as predict:
            for parts in cases:
                with self.assertRaises(ValueError):
                    comparison.fit_and_compare({}, {}, *parts)
            predict.assert_not_called()

    def test_selection_rejects_flat_gain_extra_false_alarm_or_extra_miss(self):
        for candidate in (metrics(), metrics(.95, fp=3), metrics(.95, fn=4)):
            results = {name: {'metrics': candidate} for name in comparison.NAMES}
            result = comparison.decide(results, metrics(), 'XGBoost')
            self.assertIsNone(result['candidate_for_later_review'])
            self.assertEqual(result['outcome'], 'retain_current_model')
            self.assertFalse(result['model_promoted'])

    def test_selection_shortlists_highest_eligible_and_preserves_active_on_tie(self):
        results = {'Random Forest': {'metrics': metrics(.95)}, 'XGBoost': {'metrics': metrics(.94)}}
        result = comparison.decide(results, metrics(), 'XGBoost')
        self.assertEqual(result['candidate_for_later_review'], 'Random Forest')
        self.assertFalse(result['model_promoted'])
        results['XGBoost']['metrics'] = metrics(.95)
        self.assertEqual(comparison.decide(results, metrics(), 'XGBoost')['candidate_for_later_review'], 'XGBoost')
        results['Random Forest']['metrics'] = metrics(.98, fp=3)
        self.assertEqual(comparison.decide(results, metrics(), 'XGBoost')['candidate_for_later_review'], 'XGBoost')

    def test_prediction_fingerprint_binds_row_order_and_labels(self):
        x = pd.DataFrame({'feature': [1, 2]}, index=[9, 5])
        initial = comparison.prediction_hash(x, ['BENIGN', 'AA_ATTACK'])
        self.assertNotEqual(initial, comparison.prediction_hash(x.iloc[::-1], ['BENIGN', 'AA_ATTACK']))
        self.assertNotEqual(initial, comparison.prediction_hash(x, ['AA_ATTACK', 'BENIGN']))

    def test_validation_fingerprint_binds_features_labels_and_row_order(self):
        x = pd.DataFrame({'feature': [1, 2]}, index=[9, 5])
        y = pd.Series(['BENIGN', 'AA_ATTACK'], index=x.index)
        initial = comparison.data_hash(x, y)
        self.assertNotEqual(initial, comparison.data_hash(x + 1, y))
        self.assertNotEqual(initial, comparison.data_hash(x.iloc[::-1], y.iloc[::-1]))
        self.assertNotEqual(initial, comparison.data_hash(x, y.str.lower()))

    def test_cli_rejects_unsafe_or_existing_report_before_loading_model(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(rf_search, 'RESULTS', Path(directory)), \
                patch.object(comparison.joblib, 'load') as load:
            existing = Path(directory) / 'old.json'
            existing.write_text('{}')
            for output in [ROOT / 'artifacts/metrics.json', Path(directory) / 'wrong.txt', existing]:
                with patch.object(sys, 'argv', ['validation_compare', '--output', str(output)]), self.assertRaises(SystemExit):
                    comparison.main()
            load.assert_not_called()
            self.assertEqual(existing.read_text(), '{}')


if __name__ == '__main__':
    unittest.main()
