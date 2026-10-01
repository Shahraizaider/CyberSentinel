"""Reproducible CPU-only experiments. All preprocessing fits training rows only."""
from __future__ import annotations
import json
import time
import warnings
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight
from threadpoolctl import threadpool_limits

SEED = 42
ROOT = Path(__file__).resolve().parent
ARTIFACTS = ROOT / 'artifacts'
IDENTIFIERS = {'flow id', 'source ip', 'destination ip', 'src ip', 'dst ip',
               'timestamp', 'source port', 'src port', 'unnamed: 0', 'index'}


def normalize(frame):
    frame = frame.copy()
    frame.columns = [str(c).strip().lstrip('\ufeff') for c in frame.columns]
    frame = frame.loc[:, ~frame.columns.duplicated()]
    label = next((c for c in frame if c.lower() == 'label'), None)
    if not label:
        raise ValueError('Training data needs a Label column with BENIGN and attack labels.')
    frame = frame.rename(columns={label: 'Label'}).dropna(subset=['Label'])
    frame['Label'] = frame.Label.astype(str).str.strip()
    frame = frame[frame.Label.ne('') & frame.Label.str.lower().ne('nan')]
    frame.loc[frame.Label.str.upper().isin(['BENIGN', 'NORMAL']), 'Label'] = 'BENIGN'
    return frame


def load_data(paths, limit=30000):
    """Uniform random priority sampling across all files/chunks, bounded RAM."""
    rng = np.random.default_rng(SEED)
    reservoir = pd.DataFrame()
    seen = 0
    for path in map(Path, paths):
        if path.suffix.lower() == '.parquet':
            import pyarrow.parquet as pq
            chunks = (batch.to_pandas() for batch in pq.ParquetFile(path).iter_batches(batch_size=30000))
        elif path.suffix.lower() == '.csv':
            chunks = pd.read_csv(path, chunksize=30000, low_memory=False,
                                 encoding='utf-8-sig', encoding_errors='replace')
        else:
            raise ValueError('Use CSV or Parquet network-flow files.')
        for chunk in chunks:
            chunk = normalize(chunk)
            seen += len(chunk)
            chunk['_sample_priority'] = rng.random(len(chunk))
            reservoir = pd.concat([reservoir, chunk], ignore_index=True)
            reservoir = reservoir.nsmallest(limit, '_sample_priority')
    if reservoir.empty:
        raise ValueError('No valid labeled rows found.')
    return reservoir.drop(columns='_sample_priority'), seen


def binary_metrics(y, alerted):
    truth = np.asarray(y) != 'BENIGN'
    alerted = np.asarray(alerted, dtype=bool)
    tp = int((truth & alerted).sum()); fp = int((~truth & alerted).sum())
    fn = int((truth & ~alerted).sum()); tn = int((~truth & ~alerted).sum())
    p = tp / (tp + fp) if tp + fp else 0.
    r = tp / (tp + fn) if tp + fn else 0.
    return dict(precision=p, recall=r, f1=2*p*r/(p+r) if p+r else 0.,
                false_alarm_rate=fp/(fp+tn) if fp+tn else None, tp=tp, fp=fp, fn=fn, tn=tn)


def supervised_metrics(y, pred, labels):
    return dict(accuracy=float(accuracy_score(y, pred)),
                macro_f1=float(f1_score(y, pred, average='macro', zero_division=0)),
                weighted_f1=float(f1_score(y, pred, average='weighted', zero_division=0)),
                report=classification_report(y, pred, labels=labels, output_dict=True, zero_division=0),
                confusion=confusion_matrix(y, pred, labels=labels).tolist(),
                **binary_metrics(y, np.asarray(pred) != 'BENIGN'))


def signed_log(x):
    return np.sign(x) * np.log1p(np.abs(x))


def prepare_data(frame):
    y = frame.Label.copy()
    x = frame.drop(columns=['Label'] + [c for c in frame if c.lower() in IDENTIFIERS], errors='ignore')
    x = x.apply(pd.to_numeric, errors='coerce').replace([np.inf, -np.inf], np.nan)
    x = x.loc[:, x.notna().any()]
    if x.shape[1] < 3:
        raise ValueError('At least three numeric flow features are required.')
    hashes = pd.util.hash_pandas_object(x, index=False)
    conflicts = pd.DataFrame({'hash':hashes, 'y':y}).groupby('hash').y.nunique()
    valid = ~hashes.isin(conflicts[conflicts > 1].index) & ~hashes.duplicated()
    dropped = int((~valid).sum())
    x, y = x.loc[valid].reset_index(drop=True), y.loc[valid].reset_index(drop=True)
    counts = y.value_counts()
    excluded = {k:int(v) for k,v in counts[counts < 15].items()}
    valid = y.isin(counts[counts >= 15].index)
    x, y = x.loc[valid].reset_index(drop=True), y.loc[valid].reset_index(drop=True)
    if len(x) < 200 or y.nunique() < 2 or int((y == 'BENIGN').sum()) < 100:
        raise ValueError('Need 200+ rows, 2+ classes, and 100+ BENIGN records. Each retained class needs 15 rows.')
    return x, y, dropped, excluded


def select_alert_policy(y, predicted, iso_flags, ae_flags):
    """Select on validation only; added anomaly alerts must improve F1 within 0.5% FPR."""
    base = np.asarray(predicted) != 'BENIGN'
    candidates = {'Classifier only':base, 'Classifier + Isolation Forest':base | iso_flags,
                  'Classifier + Autoencoder':base | ae_flags, 'Classifier + both anomalies':base | iso_flags | ae_flags}
    scores = {name:binary_metrics(y,flags) for name,flags in candidates.items()}
    best = 'Classifier only'
    for name,score in scores.items():
        if (score['false_alarm_rate'] is not None and score['false_alarm_rate'] <= .005
                and score['f1'] > scores[best]['f1'] + 1e-12):
            best = name
    return dict(name=best, validation=scores, false_alarm_budget=.005,
                use_isolation=best in ('Classifier + Isolation Forest','Classifier + both anomalies'),
                use_autoencoder=best in ('Classifier + Autoencoder','Classifier + both anomalies'))


def prepare_partitions(partitions):
    """Prepare train first; remove feature-identical overlap from held-out partitions."""
    train_frame=normalize(partitions['train'])
    xt,yt,dropped,excluded=prepare_data(train_frame)
    # Hash only the features the model can use, with the same dtype in every split.
    # Otherwise an integer 1 and float 1.0, or a held-out-only varying feature,
    # can hide an identical model input across capture days.
    xt=xt.loc[:,xt.nunique(dropna=True)>1].astype(np.float64)
    if xt.shape[1]<3:raise ValueError('Need at least three varying numeric training features.')
    features=xt.columns.tolist()
    seen=set(pd.util.hash_pandas_object(xt,index=False).tolist())
    frames=[xt];labels=[yt];sizes=[len(xt)];removed={'train':dropped}
    for name in ['validation','test']:
        data=normalize(partitions[name])
        missing=[f for f in features if f not in data]
        if missing:raise ValueError('Held-out data schema is missing: '+', '.join(missing[:5]))
        x=data[features].apply(pd.to_numeric,errors='coerce').replace([np.inf,-np.inf],np.nan).astype(np.float64)
        y=data.Label
        hashes=pd.util.hash_pandas_object(x,index=False)
        conflicts=pd.DataFrame({'hash':hashes,'label':y}).groupby('hash').label.nunique()
        valid=~hashes.isin(seen) & ~hashes.duplicated() & ~hashes.isin(conflicts[conflicts>1].index)
        removed[name]=int((~valid).sum());x=x.loc[valid].reset_index(drop=True);y=y.loc[valid].reset_index(drop=True)
        if x.empty:raise ValueError('Held-out partition became empty after overlap removal.')
        seen.update(pd.util.hash_pandas_object(x,index=False).tolist());frames.append(x);labels.append(y);sizes.append(len(x))
    if int((labels[1]=='BENIGN').sum())<10:raise ValueError('Validation needs at least ten benign records.')
    cuts=np.cumsum([0]+sizes);indices=[np.arange(cuts[i],cuts[i+1]) for i in range(3)]
    return pd.concat(frames,ignore_index=True),pd.concat(labels,ignore_index=True),indices,removed,excluded


def train(paths, progress=lambda message:None, limit=30000, source='Imported flow data',partitions=None,artifacts_dir=None):
    from xgboost import XGBClassifier
    started = time.time()
    progress('Reading and sampling network flows')
    split_cleaning=None
    if partitions is None:
        frame, scanned = load_data(paths, limit)
        sampled = len(frame)
        x, y, dropped, excluded = prepare_data(frame)
        train_i, rest_i = train_test_split(np.arange(len(x)), test_size=.4, stratify=y, random_state=SEED)
        val_i, test_i = train_test_split(rest_i, test_size=.5, stratify=y.iloc[rest_i], random_state=SEED)
        test_i = np.sort(test_i)
    else:
        sampled=sum(len(partitions[k]) for k in ('train','validation','test'))
        scanned=partitions['scanned_rows']
        x,y,(train_i,val_i,test_i),split_cleaning,excluded=prepare_partitions(partitions)
        dropped=sum(split_cleaning.values())
    features = x.columns[(x.iloc[train_i].nunique(dropna=True) > 1)].tolist()
    if len(features) < 3:
        raise ValueError('Need at least three varying numeric training features.')
    x = x[features]
    imputer = SimpleImputer(strategy='median')
    xt = signed_log(imputer.fit_transform(x.iloc[train_i]))
    xv = signed_log(imputer.transform(x.iloc[val_i]))
    xe = signed_log(imputer.transform(x.iloc[test_i]))
    yt, yv, ye = [y.iloc[i].to_numpy() for i in (train_i, val_i, test_i)]
    labels = sorted(y.unique().tolist())
    with threadpool_limits(limits=2):
        progress('Training Random Forest')
        t = time.time()
        rf = RandomForestClassifier(n_estimators=120, max_depth=16, min_samples_leaf=2,
                                    class_weight='balanced_subsample', n_jobs=2, random_state=SEED)
        rf.fit(xt, yt)
        rf_seconds = time.time()-t
        progress('Training XGBoost comparison')
        enc = LabelEncoder().fit(yt)
        t = time.time()
        xgb = XGBClassifier(n_estimators=100, max_depth=5, learning_rate=.09, subsample=.85,
                            colsample_bytree=.85, tree_method='hist', n_jobs=2, random_state=SEED)
        xgb.fit(xt, enc.transform(yt), sample_weight=compute_sample_weight('balanced', yt))
        xgb_seconds = time.time()-t
        progress('Training Isolation Forest on BENIGN flows')
        normal, normal_val = xt[yt == 'BENIGN'], xv[yv == 'BENIGN']
        scaler = StandardScaler().fit(normal)
        zn, zv, ze = [scaler.transform(v) for v in (normal, normal_val, xe)]
        isolation = IsolationForest(n_estimators=120, max_samples=min(512,len(zn)), n_jobs=2, random_state=SEED)
        isolation.fit(zn)
        iso_threshold = float(np.quantile(-isolation.score_samples(zv), .99))
        progress('Training neural autoencoder: input -> 32 -> 8 -> 32 -> reconstruction')
        ae = MLPRegressor(hidden_layer_sizes=(32,8,32), activation='relu', solver='adam',
                          batch_size=min(128,len(zn)), max_iter=100, early_stopping=True,
                          validation_fraction=.15, n_iter_no_change=10, random_state=SEED)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            ae.fit(zn, zn)
        training_warnings = [str(w.message) for w in caught]
        ae_threshold = float(np.quantile(np.mean((zv-ae.predict(zv))**2,axis=1), .99))
        # Lock classifier and alert policy using validation before evaluating test rows.
        validation_predictions = {'Random Forest':rf.predict(xv),
                                  'XGBoost':enc.inverse_transform(xgb.predict(xv).astype(int))}
        validation_f1 = {name:float(f1_score(yv,pred,average='macro'))
                         for name,pred in validation_predictions.items()}
        winner = max(validation_f1, key=validation_f1.get)
        classifier = xgb if winner == 'XGBoost' else rf
        all_zv = scaler.transform(xv)
        policy = select_alert_policy(yv, validation_predictions[winner],
                                     -isolation.score_samples(all_zv) > iso_threshold,
                                     np.mean((all_zv-ae.predict(all_zv))**2,axis=1) > ae_threshold)
        progress('Evaluating test split with validation-selected classifier and policy')
        iso_scores = -isolation.score_samples(ze)
        ae_scores = np.mean((ze-ae.predict(ze))**2,axis=1)
        rf_pred = rf.predict(xe)
        xgb_pred = enc.inverse_transform(xgb.predict(xe).astype(int))
        pred = xgb_pred if winner == 'XGBoost' else rf_pred
        prob = classifier.predict_proba(xe)
        iso_flags, ae_flags = iso_scores > iso_threshold, ae_scores > ae_threshold
        combined = (pred != 'BENIGN') | (iso_flags & policy['use_isolation']) | (ae_flags & policy['use_autoencoder'])
        models = {
            'Random Forest':dict(supervised_metrics(ye,rf_pred,labels), seconds=rf_seconds,
                                 validation_macro_f1=validation_f1['Random Forest']),
            'XGBoost':dict(supervised_metrics(ye,xgb_pred,labels), seconds=xgb_seconds,
                           validation_macro_f1=validation_f1['XGBoost']),
            'Isolation Forest':binary_metrics(ye,iso_flags), 'Autoencoder':binary_metrics(ye,ae_flags),
            'Combined alerts':binary_metrics(ye,combined)}
        records = [dict(index=i,id=f'FLOW-{i+1:05d}',actual=str(ye[i]),prediction=str(pred[i]),
                        random_forest=str(rf_pred[i]),xgboost=str(xgb_pred[i]),confidence=float(prob[i].max()),
                        isolation_score=float(iso_scores[i]),autoencoder_error=float(ae_scores[i]),
                        isolation_flag=bool(iso_flags[i]),autoencoder_flag=bool(ae_flags[i]),
                        status='Attack predicted' if pred[i]!='BENIGN' else ('Review required' if combined[i] else 'Benign'))
                   for i in range(len(test_i))]
        importance = sorted(zip(features,classifier.feature_importances_.tolist()),key=lambda v:v[1],reverse=True)
        metadata = dict(run_id=time.strftime('%Y%m%d-%H%M%S'),source=source,files=[Path(p).name for p in paths],
                        trained_at=time.strftime('%Y-%m-%d %H:%M:%S'),seconds=round(time.time()-started,1),
                        scanned_rows=scanned,sampled_rows=sampled,usable_rows=len(x),
                        duplicates_or_conflicts_removed=dropped,excluded_rare_classes=excluded,
                        train_rows=len(train_i),validation_rows=len(val_i),test_rows=len(test_i),
                        feature_count=len(features),features=features,labels=labels,
                        class_counts={k:int(v) for k,v in y.value_counts().items()},
                        thresholds=dict(isolation=iso_threshold,autoencoder=ae_threshold,validation_percentile=99),
                        models=models,validation_winner=winner,alert_policy=policy,
                        operational_classifier=winner,importance=[dict(feature=k,value=v) for k,v in importance[:12]],
                        autoencoder=dict(layers=[len(features),32,8,32,len(features)],epochs=int(ae.n_iter_),
                                         loss=[float(v) for v in ae.loss_curve_],warnings=training_warnings),
                        added_attack_detections=int(((ye!='BENIGN')&(pred=='BENIGN')&combined).sum()),
                        added_false_alarms=int(((ye=='BENIGN')&(pred=='BENIGN')&combined).sum()),
                        split=partitions['design'] if partitions else '60% train / 20% validation / 20% test; stratified random split after deduplication',
                        split_cleaning=split_cleaning,
                        evaluation_note=partitions['evaluation_note'] if partitions else 'The Friday test split was also inspected in the previous baseline. This is a regression comparison, not a fresh independent evaluation.',
                        limitations=[('Capture days are disjoint, but all records come from the same historical lab dataset.' if partitions else 'Random row split shares capture conditions; not a day-held-out evaluation.'),
                                     'Uniform sampling can omit rare classes. Classes below 15 sampled rows are excluded and listed.',
                                     'Sample benchmark scores do not establish real-world or zero-day detection.',
                                     'Replay is recorded test rows in sample order, not live packets or original timing.'])
        bundle = dict(rf=rf,xgb=xgb,encoder=enc,imputer=imputer,scaler=scaler,isolation=isolation,autoencoder=ae,
                      features=features,test_x=x.iloc[test_i].reset_index(drop=True),test_transformed=xe,
                      metadata=metadata,records=records,
                      split_indices=dict(train=train_i.tolist(),validation=val_i.tolist(),test=test_i.tolist()))
        output_dir=Path(artifacts_dir) if artifacts_dir else ARTIFACTS
        output_dir.mkdir(parents=True,exist_ok=True)
        temp = output_dir/'model.tmp'
        joblib.dump(bundle,temp,compress=3)
        temp.replace(output_dir/'model.joblib')
        (output_dir/'metrics.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
        pd.DataFrame(records).to_csv(output_dir/'predictions.csv',index=False)
        return bundle


def explain(bundle,index):
    import shap
    if index < 0 or index >= len(bundle['records']):
        raise ValueError('Flow does not exist.')
    row = bundle['test_transformed'][index:index+1]
    name = bundle['metadata']['operational_classifier']
    model = bundle['xgb'] if name == 'XGBoost' else bundle['rf']
    predicted = bundle['records'][index]['prediction']
    classes = bundle['encoder'].classes_ if name == 'XGBoost' else model.classes_
    ci = list(classes).index(predicted)
    result = shap.TreeExplainer(model)(row)
    all_values = np.asarray(result.values)
    base = np.asarray(result.base_values)
    if all_values.ndim == 3:
        values = all_values[0,:,ci]
        base_value = float(base[0,ci])
    else:
        # Binary XGBoost returns positive-class margin contributions only.
        direction = 1 if ci == 1 else -1
        values = all_values[0] * direction
        base_value = float(base.reshape(-1)[0]) * direction
    probability = float(model.predict_proba(row)[0,ci])
    if name == 'XGBoost':
        raw = np.asarray(model.predict(row,output_margin=True))
        explained_output = float(raw[0,ci]) if raw.ndim==2 else float(raw[0]) * (1 if ci==1 else -1)
    else:
        explained_output = probability
    terms = sorted([dict(feature=f,value=float(v),raw_value=None if pd.isna(raw) else float(raw))
                    for f,v,raw in zip(bundle['features'],values,bundle['test_x'].iloc[index])],
                   key=lambda term:abs(term['value']),reverse=True)
    return dict(model=name,predicted_class=predicted,base_value=base_value,
                probability=probability,explained_output=explained_output,
                output_unit='raw model score' if name=='XGBoost' else 'probability',
                sum_contributions=float(values.sum()),terms=terms[:10],
                other_contribution=float(sum(t['value'] for t in terms[10:])),
                note=('Tree SHAP contributions add to a raw class score, not a probability. ' if name=='XGBoost' else '') +
                     'SHAP explains this model prediction, not the cause of an attack. Inputs use signed-log feature values.')
