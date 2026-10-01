"""Strict, label-optional batch inference using the existing trained bundle."""
import csv
import io
from collections import Counter
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from engine import signed_log, explain

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 10000


def read_csv(data, features):
    if len(data) > MAX_BYTES:
        raise ValueError('Scan CSVs must be 10 MB or smaller.')
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValueError('Save the CSV with UTF-8 encoding.') from None
    try:
        reader=csv.reader(io.StringIO(text),strict=True)
        header = next(reader)
        for line,row in enumerate(reader,start=2):
            if row and len(row)!=len(header):
                raise ValueError(f'CSV line {line} has {len(row)} values; expected {len(header)}.')
            if line>MAX_ROWS+2:break
    except (StopIteration,csv.Error):
        raise ValueError('The CSV is empty or malformed.') from None
    normalized = [c.strip().lower() for c in header]
    if len(set(normalized)) != len(normalized):
        raise ValueError('CSV column names must be unique, ignoring case and surrounding spaces.')
    try:
        frame = pd.read_csv(io.StringIO(text),nrows=MAX_ROWS+1,low_memory=False)
    except (pd.errors.ParserError,pd.errors.EmptyDataError):
        raise ValueError('The CSV could not be parsed. Check delimiters and row lengths.') from None
    if not len(frame):
        raise ValueError('The CSV needs at least one data row.')
    if len(frame)>MAX_ROWS:
        raise ValueError('Scan up to 10,000 rows per file; split larger files first.')
    lookup = {c.strip().lower():c for c in frame.columns}
    missing = [f for f in features if f.lower() not in lookup]
    if missing:
        raise ValueError('Missing required features: '+', '.join(missing[:8])+(' …' if len(missing)>8 else '')+'. Download the schema template.')
    raw = frame[[lookup[f.lower()] for f in features]].copy()
    raw.columns=features
    numeric=raw.apply(pd.to_numeric,errors='coerce')
    invalid=raw.notna() & raw.astype(str).apply(lambda col:col.str.strip().ne('')) & numeric.isna()
    if invalid.any().any():
        cols=invalid.columns[invalid.any()].tolist()
        raise ValueError('Non-numeric values in: '+', '.join(cols[:8])+'. Use numeric CICFlowMeter features.')
    numeric=numeric.replace([np.inf,-np.inf],np.nan)
    empty=numeric.isna().all(axis=1)
    if empty.any():
        raise ValueError(f'CSV record {int(np.flatnonzero(empty)[0])+1} has no usable feature values.')
    info={'rows':len(numeric),'features':len(features),'imputed_cells':int(numeric.isna().sum().sum()),
          'ignored_columns':[c for c in frame if c.strip().lower() not in {f.lower() for f in features}],
          'label_used':False}
    return numeric,info


def predict(bundle,frame):
    if frame.columns.tolist()!=bundle['features']:
        raise ValueError('Feature order does not match the trained model.')
    with threadpool_limits(limits=2):
        x=signed_log(bundle['imputer'].transform(frame))
        rf=bundle['rf'].predict(x)
        xgb=bundle['encoder'].inverse_transform(bundle['xgb'].predict(x).astype(int))
        name=bundle['metadata']['operational_classifier']
        model=bundle['xgb'] if name=='XGBoost' else bundle['rf']
        prediction=xgb if name=='XGBoost' else rf
        probability=model.predict_proba(x).max(axis=1)
        z=bundle['scaler'].transform(x)
        isolation=-bundle['isolation'].score_samples(z)
        reconstruction=np.mean((z-bundle['autoencoder'].predict(z))**2,axis=1)
    threshold=bundle['metadata']['thresholds']
    policy=bundle['metadata'].get('alert_policy',{'use_isolation':True,'use_autoencoder':True})
    iso_flag=isolation>threshold['isolation'];ae_flag=reconstruction>threshold['autoencoder']
    alert=(prediction!='BENIGN') | (iso_flag & policy['use_isolation']) | (ae_flag & policy['use_autoencoder'])
    records=[dict(index=i,id=f'SCAN-{i+1:05d}',prediction=str(prediction[i]),random_forest=str(rf[i]),
                  xgboost=str(xgb[i]),confidence=float(probability[i]),isolation_score=float(isolation[i]),
                  autoencoder_error=float(reconstruction[i]),isolation_flag=bool(iso_flag[i]),autoencoder_flag=bool(ae_flag[i]),
                  status='Attack predicted' if prediction[i]!='BENIGN' else ('Review required' if alert[i] else 'Benign'))
             for i in range(len(frame))]
    return records,dict(Counter(r['status'] for r in records)),dict(Counter(r['prediction'] for r in records))


def explain_scan(bundle,frame,records,index):
    if index<0 or index>=len(records):
        raise ValueError('Scan record does not exist.')
    # Reuse the same explanation implementation without mutating the loaded model.
    row=frame.iloc[[index]].reset_index(drop=True)
    temporary=dict(bundle,test_x=row,test_transformed=signed_log(bundle['imputer'].transform(row)),records=[records[index]])
    return explain(temporary,0)
