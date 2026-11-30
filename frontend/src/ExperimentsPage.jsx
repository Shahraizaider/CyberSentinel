import React, { useEffect, useState } from 'react';
import { getExperiments } from './api.js';

const count = value => Number.isFinite(value) ? value.toLocaleString('en-US') : '—';
const score = value => Number.isFinite(value) ? value.toFixed(4) : '—';
const percent = value => Number.isFinite(value) ? `${(value * 100).toFixed(2)}%` : '—';
const params = values => Object.entries(values).map(([key, value]) => `${key.replace(/^(rf|xgb)__/, '').replaceAll('_', ' ')}: ${value}`).join(' · ');

function ReportMeta({ record }) {
  return <div className="experiment-meta"><span>Recorded {record.created_at_utc.slice(0, 10)} · Run <code>{record.reference_run_id}</code></span>
    <a href={record.download_url} download>Download recorded JSON ↓</a></div>;
}

function Unavailable({ record }) {
  return <section className="panel empty"><h2>{record.title}</h2><p>{record.message}</p></section>;
}

function CvRecord({ record }) {
  if (record.status !== 'available') return <Unavailable record={record} />;
  return <section className="panel cv-record" aria-label={`${record.title} cross-validation`}>
    <div className="panel-heading"><p className="eyebrow">TRAINING CROSS-VALIDATION</p><h2>{record.title}</h2>
      <ReportMeta record={record} />
      <div className="cv-summary"><div><span>Best mean macro-F1</span><strong>{score(record.best.mean.macro_f1)}</strong></div>
        <p>{record.candidate_count} configurations · {record.fold_count} folds · {record.fit_count} fits<br />{count(record.training_rows)} outer-training rows</p></div>
      <p className="parameter-line">{params(record.best.params)}</p>
      <p className="experiment-verdict">{record.delta_from_baseline === 0 ? 'The current settings remained best. No CV gain over baseline.' : `CV macro-F1 change from baseline: ${score(record.delta_from_baseline)}.`}</p>
    </div>
    <details className="candidate-details"><summary>Inspect all {record.candidate_count} configurations</summary>
      <div className="table-scroll" tabIndex={0} role="region" aria-label={`${record.title} candidate scores`}><table>
        <caption className="sr-only">Training CV means across three folds. FPR uses benign records only. Failed scores are unavailable.</caption>
        <thead><tr><th>Rank</th><th>Configuration</th><th>Macro-F1</th><th>Std. dev.</th><th>Attack recall</th><th>False alarms</th></tr></thead>
        <tbody>{record.candidates.map((candidate, index) => <tr key={index}>
          <td>{candidate.status === 'ok' ? candidate.rank_macro_f1 : 'Failed'}</td><th scope="row" className="configuration">{params(candidate.params)}</th>
          <td>{score(candidate.mean.macro_f1)}</td><td>{score(candidate.std.macro_f1)}</td><td>{percent(candidate.mean.attack_recall)}</td><td>{percent(candidate.mean.false_alarm_rate)}</td>
        </tr>)}</tbody>
      </table></div>
    </details>
  </section>;
}

function ConfusionMatrix({ metrics, name }) {
  const matrix = metrics.confusion_matrix;
  return <section className="panel" aria-labelledby="matrix-heading"><div className="panel-heading"><h2 id="matrix-heading">Per-class confusion matrix</h2><p>{name} · Rows are actual classes; columns are predictions.</p></div>
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Confusion matrix table"><table className="confusion-table">
      <caption className="sr-only">Validation counts. Diagonal cells are correct classifications.</caption>
      <thead><tr><th scope="col">Actual ↓ / Predicted →</th>{matrix.labels.map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
      <tbody>{matrix.counts.map((row, i) => <tr key={matrix.labels[i]}><th scope="row">{matrix.labels[i]}</th>{row.map((value, j) => <td key={j} className={i === j ? 'matrix-correct' : value > 0 ? 'matrix-error' : ''}>{count(value)}</td>)}</tr>)}</tbody>
    </table></div>
    <p className="table-note">An attack predicted as another attack is a class error, but it is still an attack alert in the binary matrix.</p>
  </section>;
}

function BinaryConfusionMatrix({ metrics, name }) {
  const { tp, fn, fp, tn } = metrics.binary_alerts;
  return <section className="panel" aria-labelledby="binary-matrix-heading">
    <div className="panel-heading"><h2 id="binary-matrix-heading">Attack vs BENIGN confusion matrix</h2>
      <p>{name} validation counts · Attack is positive; BENIGN is negative.</p></div>
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Binary attack confusion matrix table"><table className="confusion-table">
      <caption className="sr-only">Rows are actual labels and columns are predicted labels. Attack groups Bot, DDoS and PortScan.</caption>
      <thead><tr><th scope="col">Actual ↓ / Predicted →</th><th scope="col">Attack (+)</th><th scope="col">BENIGN (−)</th></tr></thead>
      <tbody>
        <tr><th scope="row">Attack (+)</th><td className="matrix-correct">{count(tp)} · TP</td><td className="matrix-error">{count(fn)} · FN</td></tr>
        <tr><th scope="row">BENIGN (−)</th><td className="matrix-error">{count(fp)} · FP</td><td className="matrix-correct">{count(tn)} · TN</td></tr>
      </tbody>
    </table></div>
    <p className="table-note">Attack includes Bot, DDoS and PortScan. Precision = TP ÷ (TP + FP): how many predicted attacks were attacks. Recall = TP ÷ (TP + FN): how many actual attacks were caught.</p>
  </section>;
}

function ValidationRecord({ record }) {
  const [name, setName] = useState('XGBoost');
  if (record.status !== 'available') return <Unavailable record={record} />;
  const model = record.models[name];
  const metrics = model.metrics;
  const counts = record.validation_class_counts;
  const attacks = Object.entries(counts).filter(([label]) => label !== 'BENIGN').reduce((sum, [, value]) => sum + value, 0);
  const unchanged = record.decision.outcome === 'retain_current_model';
  return <>
    <section className="panel validation-record" aria-label="Recorded validation comparison">
      <div className="panel-heading"><p className="eyebrow">VALIDATION · PREVIOUSLY INSPECTED SPLIT</p><h2>Frozen model comparison</h2><ReportMeta record={record} />
        <p>{count(record.training_rows)} training rows · {count(record.validation_rows)} validation rows · Classifier predictions only</p>
        <div className="experiment-verdict"><strong>{unchanged ? 'Decision: retain the recorded model' : 'Candidate identified for separate review'}</strong><p>{unchanged ? 'Neither refit improved on the saved active classifier under the declared rule.' : `Candidate: ${record.decision.candidate_for_later_review}. This record does not promote a model.`} No model was promoted by this experiment.</p></div>
      </div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Validation comparison table"><table>
        <caption className="sr-only">Validation results, separate from CV scores and saved test metrics.</caption>
        <thead><tr><th>Refitted model</th><th>Macro-F1</th><th>False alarms</th><th>Missed attacks</th><th>Changed predictions*</th></tr></thead>
        <tbody>{Object.entries(record.models).map(([label, row]) => <tr key={label}><th scope="row">{label}</th><td>{score(row.metrics.macro_f1)}</td><td>{row.metrics.binary_alerts.fp} / {count(counts.BENIGN)}</td><td>{row.metrics.binary_alerts.fn} / {count(attacks)}</td><td>{count(row.prediction_disagreements_with_saved_same_family)}</td></tr>)}</tbody>
      </table></div>
      <p className="table-note">*Compared with the saved classifier from the same model family, on these validation rows.</p>
      <details className="candidate-details"><summary>How the decision was made</summary><p>A candidate needs higher macro-F1, with no extra false alarms or missed attacks compared with the saved XGBoost classifier. A gain must exceed 1e-12. Ties prefer the active family, then Random Forest. An eligible candidate would still need separate review. Anomaly models and thresholds were kept fixed and excluded from this comparison.</p></details>
    </section>
    <div className="experiment-model-control"><div><h2>Explore class errors</h2><p>Switch models to inspect the same validation records.</p></div><label>Model for class details<select value={name} onChange={event => setName(event.target.value)}>{Object.keys(record.models).map(label => <option key={label}>{label}</option>)}</select></label></div>
    <div className="metrics experiment-metrics">
      <article className="metric"><span>Validation macro-F1</span><strong>{score(metrics.macro_f1)}</strong><small>Equal weight for each retained class</small></article>
      <article className="metric"><span>Benign false-alarm rate</span><strong>{percent(metrics.binary_alerts.false_alarm_rate)}</strong><small>{metrics.binary_alerts.fp} of {count(counts.BENIGN)} benign records</small></article>
      <article className="metric"><span>Attack recall</span><strong>{percent(metrics.binary_alerts.recall)}</strong><small>{metrics.binary_alerts.fn} missed of {count(attacks)} attack records</small></article>
    </div>
    <section className="panel" aria-labelledby="class-heading"><div className="panel-heading"><h2 id="class-heading">Per-class performance</h2><p>{name} · Support is the number of actual records in each class.</p></div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Per-class results"><table><thead><tr><th>Class</th><th>Precision</th><th>Recall</th><th>F1</th><th>Support</th></tr></thead>
        <tbody>{Object.entries(metrics.per_class).map(([label, row]) => <tr key={label}><th scope="row">{label}</th><td>{percent(row.precision)}</td><td>{percent(row.recall)}</td><td>{score(row['f1-score'])}</td><td>{count(row.support)}</td></tr>)}</tbody>
      </table></div>
      <p className="table-note minority-note">Bot has only {count(counts.Bot)} validation records. {name}'s Bot precision is {percent(metrics.per_class.Bot.precision)}; overall accuracy alone hides this class's errors. This small sample does not establish performance on new traffic.</p>
    </section>
    <BinaryConfusionMatrix metrics={metrics} name={name} />
    <ConfusionMatrix metrics={metrics} name={name} />
  </>;
}

export default function ExperimentsPage() {
  const [tab, setTab] = useState('validation');
  const [refresh, setRefresh] = useState(0);
  const [view, setView] = useState({ loading: true, data: null, error: null });
  useEffect(() => {
    const controller = new AbortController();
    setView({ loading: true, data: null, error: null });
    getExperiments({ signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setView({ loading: false, data, error: null }); })
      .catch(error => { if (!controller.signal.aborted) setView({ loading: false, data: null, error }); });
    return () => controller.abort();
  }, [refresh]);
  const { loading, data, error } = view;
  const records = data?.experiments || [];
  const stale = records.some(record => record.status === 'available' && record.matches_active_run === false);
  return <>
    <div className="page-heading"><div><p className="eyebrow">EXPERIMENT NOTEBOOK</p><h1>Experiment results</h1><p>Follow the parameter searches and inspect the errors they leave behind.</p></div><button onClick={() => setRefresh(value => value + 1)} disabled={loading}>{loading ? 'Loading…' : 'Refresh reports'}</button></div>
    <p className="notice experiment-context"><strong>Recorded Friday benchmark.</strong> CV scores describe selection within training folds. Validation was previously used for model selection. Neither is a fresh independent test; saved test metrics are on the <a href="#overview">overview</a>.</p>
    {loading && <div className="notice" role="status">Loading recorded experiments…</div>}
    {error && <div className="notice error" role="alert"><h2>Could not load experiment results</h2><p>{error.message}</p>{error.status === 401 && <a href="/login">Sign in</a>}</div>}
    {data && <>
      {!data.active_run_id && <p className="notice">No active model is loaded. You can still inspect these historical reports.</p>}
      {stale && <p className="notice error" role="status">The active run is {data.active_run_id}. These reports describe an earlier run; their scores do not describe the current model.</p>}
      <div className="experiment-tabs" role="group" aria-label="Experiment stage"><button aria-pressed={tab === 'validation'} onClick={() => setTab('validation')}>Validation comparison</button><button aria-pressed={tab === 'cv'} onClick={() => setTab('cv')}>Training cross-validation</button></div>
      {records.length === 0 && <section className="panel empty"><h2>No recorded experiments</h2><p>Published experiment reports will appear here when available.</p></section>}
      {tab === 'validation' && records.filter(record => record.kind === 'validation').map(record => <ValidationRecord key={record.id} record={record} />)}
      {tab === 'cv' && <><p className="experiment-stage-note">Each search uses the same three folds within outer training. Means and standard deviations below are CV selection scores, not validation or test scores.</p>{records.filter(record => record.kind === 'cv').map(record => <CvRecord key={record.id} record={record} />)}</>}
    </>}
  </>;
}
