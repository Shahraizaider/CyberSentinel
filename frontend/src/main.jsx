import React, { StrictMode, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { getOverview } from './api.js';
import ScanPage from './ScanPage.jsx';
import ExperimentsPage from './ExperimentsPage.jsx';
import AiReviewPage from './AiReviewPage.jsx';
import './styles.css';
import './assistant.css';

const number = value => value == null ? '—' : Number(value).toLocaleString();
const percent = value => Number.isFinite(value) ? `${(value * 100).toFixed(2)}%` : '—';

function Navigation({ view }) {
  return <aside className="sidebar">
    <a className="brand" href="/react/"><span className="brand-mark">C</span><span>CyberSentinel<small>NETWORK RESEARCH</small></span></a>
    <p className="nav-caption">WORKSPACE</p>
    <nav aria-label="Workspace">
      <a className={view === 'overview' ? 'active' : ''} aria-current={view === 'overview' ? 'page' : undefined} href="#overview">Overview</a>
      <a className={view === 'scan' ? 'active' : ''} aria-current={view === 'scan' ? 'page' : undefined} href="#scan">Scan CSV / JSON</a>
      <a className={view === 'assistant' ? 'active' : ''} aria-current={view === 'assistant' ? 'page' : undefined} href="#assistant">AI report review</a>
      <a className={view === 'experiments' ? 'active' : ''} aria-current={view === 'experiments' ? 'page' : undefined} href="#experiments">Experiment results</a>
      <a href="/#models">Model comparison <span>↗</span></a>
      <a href="/#dataset">Dataset and evaluation <span>↗</span></a>
    </nav>
    <p className="sidebar-note">A research prototype for understanding model predictions.</p>
  </aside>;
}

function MetricCard({ label, value, note }) {
  return <article className="metric"><span>{label}</span><strong>{value}</strong><small>{note}</small></article>;
}

function ModelComparison({ models, selected }) {
  return <section className="panel" aria-labelledby="models-title">
    <div className="panel-heading"><div><h2 id="models-title">Recorded model comparison</h2><p>Results from the saved run and its declared test split.</p></div></div>
    <div className="table-scroll"><table>
      <caption className="sr-only">Saved model metrics. Macro F1 is multiclass; recall and false alarms measure attack versus benign.</caption>
      <thead><tr><th>Model</th><th>Macro F1</th><th>Attack recall</th><th>Benign false alarms</th></tr></thead>
      <tbody>{Object.entries(models || {}).map(([name, scores]) => <tr key={name}>
        <th scope="row">{name}{name === selected && <span className="selected">Selected</span>}</th>
        <td>{percent(scores.macro_f1)}</td><td>{percent(scores.recall)}</td><td>{percent(scores.false_alarm_rate)}</td>
      </tr>)}</tbody>
    </table></div>
    <p className="table-note">Anomaly detectors do not have a multiclass Macro F1. A high score on this split does not establish performance on unfamiliar traffic.</p>
  </section>;
}

function OverviewPage() {
  const [refresh, setRefresh] = useState(0);
  const [view, setView] = useState({ loading: true, status: null, summary: null, error: null });
  useEffect(() => {
    const controller = new AbortController();
    setView({ loading: true, status: null, summary: null, error: null });
    getOverview({ signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setView({ ...data, loading: false, error: null }); })
      .catch(error => { if (!controller.signal.aborted) setView({ loading: false, status: null, summary: null, error }); });
    return () => controller.abort();
  }, [refresh]);
  const { loading, error, status, summary } = view;
  return <>
      <div className="page-heading"><div><p className="eyebrow">RESEARCH WORKSPACE</p><h1>Model overview</h1><p>Inspect the current saved model and its evaluation record.</p></div>
        <button onClick={() => setRefresh(value => value + 1)} disabled={loading}>{loading ? 'Loading…' : 'Refresh data'}</button>
      </div>
      {loading && <div className="notice" role="status">Loading the model record from the service…</div>}
      {error && <div className="notice error" role="alert"><h2>Could not load the overview</h2><p>{error.message}</p>{error.status === 401 && <a href="/login">Sign in</a>}</div>}
      {!loading && !error && !summary && <section className="panel empty"><h2>No saved model is available</h2><p>{status?.message || 'The service is ready, but no model has been loaded.'}</p><a href="/#training">Open training lab ↗</a></section>}
      {summary && <>
        <div className="run-line"><span className="dot" />Saved model loaded <span className="run-id">Run {summary.run_id}</span></div>
        {status.training && <div className="notice" role="status">{status.message} The overview below describes the currently saved run.</div>}
        {status.error && <div className="notice error" role="alert">Last training attempt: {status.error}</div>}
        <div className="metrics">
          <MetricCard label="Selected classifier" value={summary.operational_classifier || '—'} note="Chosen using validation data" />
          <MetricCard label="Test records" value={number(summary.test_rows)} note="Saved benchmark split" />
          <MetricCard label="Numeric features" value={number(summary.feature_count)} note="Required by the model bundle" />
          <MetricCard label="Training duration" value={summary.seconds == null ? '—' : `${summary.seconds}s`} note="Recorded for this run" />
        </div>
        <ModelComparison models={summary.models} selected={summary.operational_classifier} />
        <section className="panel provenance"><h2>Experiment context</h2><dl>
          <div><dt>Source</dt><dd>{summary.source}</dd></div>
          <div><dt>Train / validation / test</dt><dd>{number(summary.train_rows)} / {number(summary.validation_rows)} / {number(summary.test_rows)}</dd></div>
          <div><dt>Trained at</dt><dd>{summary.trained_at}</dd></div>
          <div><dt>Alert policy</dt><dd>{summary.alert_policy?.name || 'Not recorded'}</dd></div>
        </dl><p className="notice">{summary.evaluation_note || 'Historical benchmark results describe this experiment, not live network protection.'}</p></section>
      </>}
  </>;
}

function App() {
  const readView = () => ({ '#scan': 'scan', '#experiments': 'experiments', '#assistant': 'assistant' }[window.location.hash] || 'overview');
  const [view, setView] = useState(readView);
  useEffect(() => {
    const changed = () => setView(readView());
    window.addEventListener('hashchange', changed);
    return () => window.removeEventListener('hashchange', changed);
  }, []);
  return <div className="app-shell"><Navigation view={view} /><main>
    <header className="topbar"><span>Workspace / {{ scan: 'Scan CSV / JSON', assistant: 'AI report review', experiments: 'Experiment results', overview: 'Overview' }[view]}</span><a href="/">Open full dashboard ↗</a></header>
    <div className="content">{view === 'scan' ? <ScanPage /> : view === 'experiments' ? <ExperimentsPage /> : view === 'assistant' ? <AiReviewPage /> : <OverviewPage />}</div>
  </main></div>;
}

createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>);
