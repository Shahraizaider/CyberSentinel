import json
import sys
import unittest
from pathlib import Path
import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import engine
import app as service


class PipelineTests(unittest.TestCase):
    def test_false_alarm_denominator_is_benign_only(self):
        result = engine.binary_metrics(['BENIGN','BENIGN','DDoS','DDoS'],[True,False,True,True])
        self.assertEqual(result['false_alarm_rate'],.5)
        self.assertEqual(result['recall'],1.)
        self.assertAlmostEqual(result['precision'],2/3)

    def test_binary_confusion_counts_follow_actual_rows_and_predicted_columns(self):
        truth = ['DDoS', 'PortScan', 'BENIGN', 'BENIGN']
        predicted_attack = np.asarray(['DDoS', 'BENIGN', 'PortScan', 'BENIGN']) != 'BENIGN'
        result = engine.binary_metrics(truth, predicted_attack)
        self.assertEqual((result['tp'], result['fn'], result['fp'], result['tn']), (1, 1, 1, 1))
        self.assertEqual(result['precision'], .5)
        self.assertEqual(result['recall'], .5)

    def test_normalization_and_unsupported_csv(self):
        frame = engine.normalize(pd.DataFrame({' Flow Duration ':[1,2], ' Label ':[' benign ','DDoS']}))
        self.assertEqual(frame.columns.tolist(),['Flow Duration','Label'])
        self.assertEqual(frame.Label.tolist(),['BENIGN','DDoS'])
        with self.assertRaisesRegex(ValueError,'Label'):
            engine.normalize(pd.DataFrame({'feature':[1]}))

    def test_duplicate_conflict_and_identity_removal(self):
        frame = pd.DataFrame({'x':range(300),'y':np.arange(300)*2,'z':np.arange(300)%7,
                              'Source IP':['1.2.3.4']*300,'Timestamp':range(300),
                              'Label':['BENIGN']*180+['DDoS']*120})
        duplicate = frame.iloc[[1]].copy()
        conflicting = frame.iloc[[2]].copy();conflicting['Label']='DDoS'
        x,y,dropped,excluded = engine.prepare_data(pd.concat([frame,duplicate,conflicting],ignore_index=True))
        self.assertNotIn('Source IP',x.columns)
        self.assertNotIn('Timestamp',x.columns)
        self.assertEqual(dropped,3)
        self.assertEqual(len(x),299)
        self.assertFalse((x.x==2).any())

    def test_alert_policy_rejects_noise_and_accepts_validated_improvement(self):
        y=np.array(['BENIGN']*1000+['DDoS']*100)
        prediction=y.copy();prediction[-1]='BENIGN'
        noise=np.zeros(len(y),dtype=bool);noise[:10]=True
        clean=np.zeros(len(y),dtype=bool)
        result=engine.select_alert_policy(y,prediction,noise,clean)
        self.assertEqual(result['name'],'Classifier only')
        useful=clean.copy();useful[-1]=True
        result=engine.select_alert_policy(y,prediction,noise,useful)
        self.assertEqual(result['name'],'Classifier + Autoencoder')
        self.assertFalse(result['use_isolation'])

    def test_signed_log_preserves_negative_values(self):
        result = engine.signed_log(np.array([[-2.,0.,2.]]))
        self.assertTrue(np.all(np.isfinite(result)))
        self.assertAlmostEqual(result[0,0],-result[0,2])


@unittest.skipUnless((ROOT/'artifacts/model.joblib').exists(),'Requires a trained local model')
class TrainedArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle=joblib.load(ROOT/'artifacts/model.joblib')

    def test_classifier_and_policy_match_validation_selection(self):
        m=self.bundle['metadata'];c=m['operational_classifier']
        self.assertEqual(c,max(['Random Forest','XGBoost'],key=lambda name:m['models'][name]['validation_macro_f1']))
        policy=m['alert_policy'];scores=policy['validation']
        if policy['name']!='Classifier only':
            self.assertGreater(scores[policy['name']]['f1'],scores['Classifier only']['f1'])
            self.assertLessEqual(scores[policy['name']]['false_alarm_rate'],.005)
        key='xgboost' if c=='XGBoost' else 'random_forest'
        self.assertTrue(all(r['prediction']==r[key] for r in self.bundle['records']))

    def test_splits_are_disjoint(self):
        split=self.bundle['split_indices']
        sets=[set(split[name]) for name in ['train','validation','test']]
        self.assertFalse(sets[0]&sets[1] or sets[0]&sets[2] or sets[1]&sets[2])
        self.assertEqual(sum(map(len,sets)),self.bundle['metadata']['usable_rows'])

    def test_saved_metrics_match_predictions(self):
        records=self.bundle['records']
        metrics=engine.binary_metrics([r['actual'] for r in records],[r['status']!='Benign' for r in records])
        self.assertEqual(metrics,self.bundle['metadata']['models']['Combined alerts'])
        self.assertEqual(len(records),self.bundle['metadata']['test_rows'])

    def test_shap_additivity_and_real_class(self):
        records=self.bundle['records']
        index=next(r['index'] for r in records if r['prediction']!='BENIGN')
        result=engine.explain(self.bundle,index)
        self.assertAlmostEqual(result['base_value']+result['sum_contributions'],result['explained_output'],places=5)
        self.assertEqual(result['predicted_class'],records[index]['prediction'])
        self.assertTrue(result['terms'])

    def test_http_boundary_and_exports(self):
        service.state['bundle']=self.bundle
        client=service.app.test_client()
        self.assertEqual(client.get('/').status_code,200)
        self.assertEqual(client.post('/api/train').status_code,403)
        self.assertEqual(client.get('/api/summary',headers={'Host':'attacker.example'}).status_code,400)
        self.assertEqual(client.get('/api/export/metrics').status_code,200)
        rows=client.get('/api/flows').get_json()['records']
        self.assertEqual(len(rows),len(self.bundle['records']))
        self.assertEqual(client.get('/api/explain/0?run=wrong-run').status_code,409)
        result=client.post('/api/train',headers={'X-Session-Token':service.TOKEN},data={'limit':'50'})
        self.assertEqual(result.status_code,400)


if __name__=='__main__':
    unittest.main()
