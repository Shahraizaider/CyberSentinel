"""Strict, label-optional batch inference using the existing trained bundle."""
import csv
import io
import json
import math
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
    return validate_frame(frame, features)


def read_json(data, features):
    """Accept a JSON array of flat records, using the CSV feature contract."""
    if len(data) > MAX_BYTES:
        raise ValueError('Scan files must be 10 MB or smaller.')

    def unique_object(pairs):
        result = {}
        seen = set()
        for key, value in pairs:
            normalized = key.strip().lower()
            if normalized in seen:
                raise ValueError('JSON field names must be unique, ignoring case and spaces.')
            seen.add(normalized)
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError('JSON numbers must be finite; use null for a missing value.')

    def finite_float(value):
        parsed = float(value)
        if not math.isfinite(parsed):
            reject_constant(value)
        return parsed

    try:
        records = json.loads(data.decode('utf-8-sig'), object_pairs_hook=unique_object,
                             parse_constant=reject_constant, parse_float=finite_float)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise ValueError('Use UTF-8 JSON containing an array of flow objects.') from None
    if not isinstance(records, list) or not records:
        raise ValueError('JSON must be a non-empty array of flow objects.')
    if len(records) > MAX_ROWS:
        raise ValueError('Scan up to 10,000 rows per file; split larger files first.')
    expected = {f.lower() for f in features}
    normalized = []
    for index, record in enumerate(records, 1):
        if not isinstance(record, dict):
            raise ValueError(f'JSON record {index} must be an object.')
        row = {key.strip().lower(): value for key, value in record.items()}
        if not expected.issubset(row):
            raise ValueError(f'JSON record {index} is missing required features. Use null for missing measurements.')
        if any(isinstance(v, (dict, list, bool)) for v in row.values()):
            raise ValueError(f'JSON record {index} must contain flat scalar values, not nested objects or booleans.')
        normalized.append(row)
    return validate_frame(pd.DataFrame(normalized), features)


def read_upload(data, filename, features):
    extension = filename.rsplit('.', 1)[-1].lower()
    readers = {'csv': read_csv, 'json': read_json}
    if extension not in readers:
        raise ValueError('Choose a CSV or JSON flow file. Use PDF review for documents.')
    frame, info = readers[extension](data, features)
    return frame, dict(info, input_format=extension)


def validate_frame(frame, features):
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
