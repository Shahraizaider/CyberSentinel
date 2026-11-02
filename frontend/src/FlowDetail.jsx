import { useEffect, useRef, useState } from 'react';
import { getScanExplanation } from './api.js';
import { contribution, modelOutput, rawValue } from './explanation.js';
import RecordAssistant from './RecordAssistant.jsx';

const percent = value => Number.isFinite(value) ? `${(value * 100).toFixed(2)}%` : '—';

function Explanation({ data }) {
  const raw = data.output_unit === 'raw model score';
  const largest = Math.max(...data.terms.map(term => Math.abs(term.value)), Math.abs(data.other_contribution), 1e-12);
  const terms = [...data.terms, { feature: 'All remaining features', value: data.other_contribution, other: true }];
  return <>
    <p className="notice">Contributions explain <strong>{data.predicted_class}</strong>. {raw ? 'XGBoost contributions add to a raw class score, not a percentage or probability.' : 'Random Forest contributions add to the predicted-class probability; changes are shown in percentage points (pp).'} Positive values raise that class output; negative values lower it.</p>
    <div className="shap-legend"><span>← Lower class output</span><span>Higher class output →</span></div>
    <ul className="shap-terms" aria-label="SHAP feature contributions">{terms.map(term => <li key={term.feature}>
      <div className="shap-feature"><strong>{term.feature}</strong>{!term.other && <small>Input: {rawValue(term.raw_value)}</small>}</div>
      <div className="shap-bar" aria-hidden="true"><span className="shap-negative">{term.value < 0 && <i style={{ width: `${Math.abs(term.value) / largest * 100}%` }} />}</span><span className="shap-positive">{term.value >= 0 && <i style={{ width: `${Math.abs(term.value) / largest * 100}%` }} />}</span></div>
      <span className="shap-value">{contribution(term.value, data.output_unit)}</span>
    </li>)}</ul>
    <div className="shap-total"><strong>How the values add up</strong><p>Baseline {modelOutput(data.base_value, data.output_unit)} + total contributions ({contribution(data.sum_contributions, data.output_unit)}) = {modelOutput(data.explained_output, data.output_unit)} {raw ? 'raw score' : '(probability scale)'}</p><p>The total includes the {data.terms.length} displayed features and all remaining features. Displayed values are rounded. Model probability: {percent(data.probability)}.</p></div>
    <p className="table-note">{data.note} Input values above are the original flow values; missing inputs use the saved training imputer. SHAP describes the model's calculation and does not prove an attack.</p>
  </>;
}

export default function FlowDetail({ scanId, row, summary, onClose }) {
  const heading = useRef(null);
  const [refresh, setRefresh] = useState(0);
  const [view, setView] = useState({ loading: true, data: null, error: null });
  useEffect(() => { heading.current?.focus(); }, []);
  useEffect(() => {
    const controller = new AbortController();
    setView({ loading: true, data: null, error: null });
    getScanExplanation(scanId, row, summary, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setView({ loading: false, data, error: null }); })
      .catch(error => { if (!controller.signal.aborted) setView({ loading: false, data: null, error }); });
    return () => controller.abort();
  }, [scanId, row, summary, refresh]);
  return <section className="panel flow-detail" aria-labelledby="flow-detail-title">
    <div className="panel-heading scan-heading"><div><p className="eyebrow">SAVED SCAN RECORD</p><h2 id="flow-detail-title" tabIndex={-1} ref={heading}>Inspect {row.id}</h2><p>Model run {summary.run_id} · {summary.classifier}</p></div><button type="button" onClick={onClose}>Close details</button></div>
    <div className="flow-detail-body"><dl className="flow-facts">
      <div><dt>Prediction</dt><dd>{row.prediction}</dd></div><div><dt>Status</dt><dd>{row.status}</dd></div>
      <div><dt>Model probability</dt><dd>{percent(row.confidence)} <small>(uncalibrated)</small></dd></div>
      <div><dt>Random Forest</dt><dd>{row.random_forest}</dd></div><div><dt>XGBoost</dt><dd>{row.xgboost}</dd></div>
    </dl><p className="table-note">These are saved predictions for an uploaded flow. No actual label was used, and this probability is not a measured accuracy.</p>
    <h3>Why this prediction?</h3>
    {view.loading && <p className="notice" role="status">Calculating Tree SHAP for this record…</p>}
    {view.error && <div className="notice error" role="alert"><p>{view.error.message}</p>{view.error.status === 401 ? <a href="/login">Sign in</a> : <button type="button" onClick={() => setRefresh(value => value + 1)}>Retry explanation</button>}</div>}
    {view.data && <><Explanation data={view.data} /><RecordAssistant key={`${scanId}-${row.index}-${summary.run_id}`} scanId={scanId} row={row} summary={summary} /></>}
    </div>
  </section>;
}
