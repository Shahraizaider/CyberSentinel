import { useEffect, useRef, useState } from 'react';
import { createScan, getJson, getScanResults, validateScanFile } from './api.js';
import FlowDetail from './FlowDetail.jsx';

const number = value => Number(value ?? 0).toLocaleString();
const percent = value => Number.isFinite(value) ? `${(value * 100).toFixed(2)}%` : '—';

function ErrorNotice({ error }) {
  if (!error) return null;
  return <div className="notice error" role="alert"><p>{error.message}</p>{error.status === 401 && <a href="/login">Sign in</a>}{error.status === 403 && <p>Reload this page, then try again.</p>}</div>;
}

function ScanResults({ id }) {
  const [selected, setSelected] = useState(null);
  const trigger = useRef(null);
  const [queryInput, setQueryInput] = useState('');
  const [params, setParams] = useState({ page: 0, filter: 'all', query: '' });
  const [refresh, setRefresh] = useState(0);
  const [view, setView] = useState({ loading: true, data: null, error: null });
  useEffect(() => {
    const controller = new AbortController();
    setSelected(null);
    setView(old => ({ ...old, loading: true, error: null }));
    getScanResults(id, { ...params, signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setView({ loading: false, data, error: null }); })
      .catch(error => { if (!controller.signal.aborted) setView({ loading: false, data: null, error }); });
    return () => controller.abort();
  }, [id, params, refresh]);
  const { data, loading, error } = view;
  const summary = data?.summary;
  const maxPage = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  return <><section className="panel scan-results" aria-labelledby="scan-results-title">
    <div className="panel-heading scan-heading"><div><h2 id="scan-results-title">Scan results</h2>{summary && <p>{summary.filename} · {number(summary.rows)} records</p>}</div>
      <div className="action-links"><a href={`/api/scans/${id}/export`}>Download CSV</a><a href={`/api/scans/${id}/report`}>PDF report</a></div>
    </div>
    {loading && <p className="scan-status" role="status">Loading results…</p>}
    <div className="scan-errors"><ErrorNotice error={error} />{error && <button type="button" onClick={() => setRefresh(value => value + 1)}>Retry results</button>}</div>
    {summary && <>
      <div className="scan-counts"><span><strong>{number(summary.counts?.['Attack predicted'])}</strong> Attack predicted</span><span><strong>{number(summary.counts?.['Review required'])}</strong> Review required</span><span><strong>{number(summary.counts?.Benign)}</strong> Benign</span></div>
      <div className="scan-context"><p>{summary.classifier} · model {summary.run_id} · {summary.policy}</p><p>{number(summary.imputed_cells)} cells imputed. Labels were not used; these predictions have no measured accuracy.</p></div>
    </>}
    <div className="scan-controls">
      <label>Show<select value={params.filter} disabled={loading} onChange={event => setParams(old => ({ ...old, filter: event.target.value, page: 0 }))}><option value="all">All results</option><option value="alerts">Alerts</option><option value="benign">Benign</option></select></label>
      <form onSubmit={event => { event.preventDefault(); setParams(old => ({ ...old, query: queryInput.trim(), page: 0 })); }}>
        <label htmlFor="scan-search">Search records</label><div><input id="scan-search" type="search" value={queryInput} onChange={event => setQueryInput(event.target.value)} placeholder="Record ID, prediction or status" /><button type="submit" disabled={loading}>Search</button></div>
      </form>
    </div>
    {data && <><div className="table-scroll" aria-busy={loading}><table>
      <caption className="sr-only">Flow predictions for the selected saved scan. Model probability is not a measured accuracy.</caption>
      <thead><tr><th>Record</th><th>Prediction</th><th>Model probability</th><th>Status</th></tr></thead>
      <tbody>{data.records.map(row => <tr key={row.id}><th scope="row"><button type="button" className="record-link" aria-label={`Inspect ${row.id}`} aria-pressed={selected?.id === row.id} disabled={loading} onClick={event => { trigger.current = event.currentTarget; setSelected(row); }}>{row.id}</button></th><td>{row.prediction}</td><td>{percent(row.confidence)}</td><td><span className={`scan-badge ${row.status === 'Benign' ? 'benign' : 'alert'}`}>{row.status}</span></td></tr>)}
        {!data.records.length && <tr><td colSpan="4">No records match this search and filter.</td></tr>}
      </tbody>
    </table></div><div className="scan-pagination"><span>{number(data.total)} matches · Page {data.page + 1} of {maxPage}</span><div>
      <button type="button" disabled={loading || data.page === 0} onClick={() => setParams(old => ({ ...old, page: data.page - 1 }))}>Previous</button>
      <button type="button" disabled={loading || data.page + 1 >= maxPage} onClick={() => setParams(old => ({ ...old, page: data.page + 1 }))}>Next</button>
    </div></div><p className="table-note">Select a record ID to inspect its prediction and SHAP explanation. Probability describes the predicted class; it is not proof of an attack. Downloads include the complete saved scan.</p></>}
  </section>{selected && summary && <FlowDetail key={`${id}-${selected.index}`} scanId={id} row={selected} summary={summary} onClose={() => { setSelected(null); trigger.current?.focus(); }} />}</>;
}

export default function ScanPage() {
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState(null);
  const [completed, setCompleted] = useState(null);
  const [scanId, setScanId] = useState(null);
  const [history, setHistory] = useState([]);
  const [setup, setSetup] = useState({ loading: true, ready: false, error: null });
  const [refresh, setRefresh] = useState(0);
  const [historyError, setHistoryError] = useState(null);
  const uploadRequest = useRef(null);
  const busy = useRef(false);
  useEffect(() => {
    const controller = new AbortController();
    setSetup({ loading: true, ready: false, error: null });
    getJson('/api/status', { signal: controller.signal })
      .then(status => { if (!controller.signal.aborted) setSetup({ loading: false, ready: status.ready, maxBytes: status.scan_max_bytes, error: null }); })
      .catch(error => { if (!controller.signal.aborted) setSetup({ loading: false, ready: false, error }); });
    setHistoryError(null);
    getJson('/api/scans', { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setHistory(data.scans); })
      .catch(error => { if (!controller.signal.aborted) setHistoryError(error); });
    return () => controller.abort();
  }, [refresh]);
  useEffect(() => () => uploadRequest.current?.abort(), []);

  async function submit(event) {
    event.preventDefault();
    if (busy.current || !setup.ready) return;
    try { validateScanFile(file, setup.maxBytes); } catch (error) { setUploadError(error); return; }
    busy.current = true;
    const controller = new AbortController();
    uploadRequest.current = controller;
    setUploading(true); setUploadError(null); setCompleted(null);
    try {
      const result = await createScan(file, { signal: controller.signal });
      if (controller.signal.aborted) return;
      setScanId(result.summary.id);
      setCompleted(result.summary);
      setHistory(old => [result.summary, ...old.filter(scan => scan.id !== result.summary.id)].slice(0, 30));
    } catch (error) {
      if (!controller.signal.aborted) setUploadError(error);
    } finally {
      busy.current = false;
      if (!controller.signal.aborted) setUploading(false);
    }
  }

  return <>
    <div className="page-heading"><div><p className="eyebrow">FLOW ANALYSIS</p><h1>Scan new traffic</h1><p>Upload flow features and inspect predictions from the saved model.</p></div><button type="button" disabled={uploading || setup.loading} onClick={() => setRefresh(value => value + 1)}>Refresh workspace</button></div>
    {setup.loading && <div className="notice" role="status">Checking model availability…</div>}
    <ErrorNotice error={setup.error} />
    {!setup.loading && !setup.error && !setup.ready && <div className="notice">No saved model is loaded. New scans are unavailable; saved results can still be opened.</div>}
    <div className="scan-layout"><section className="panel scan-upload" aria-labelledby="upload-title">
      <h2 id="upload-title">Choose a flow file</h2><p>CSV or JSON, up to {(setup.maxBytes || 10 * 1024 * 1024) / (1024 * 1024)} MB and 10,000 records. Required fields must match the feature template. A Label field is optional and will be ignored.</p>
      <form onSubmit={submit}>
        <label htmlFor="flow-csv">CSV or JSON file</label><input id="flow-csv" type="file" accept=".csv,.json,text/csv,application/json" disabled={uploading || !setup.ready} onChange={event => { setFile(event.target.files[0] || null); setUploadError(null); setCompleted(null); }} />
        {file && <p className="file-name">{file.name} · {(file.size / 1024).toFixed(1)} KB</p>}
        <button type="submit" disabled={uploading || !setup.ready || !file}>{uploading ? 'Scanning…' : 'Run scan'}</button>
      </form>
      <div className="scan-progress" aria-live="polite">{uploading && <p>Checking features and running the saved models. Please keep this page open.</p>}{completed && <p>Scan saved: {number(completed.rows)} records from {completed.filename}.</p>}</div>
      <ErrorNotice error={uploadError} />
      {setup.ready && <div className="action-links"><a href="/api/scans/schema">Feature template</a><a href="/api/scans/example">Example CSV</a><a href="/api/scans/example?format=json">Example JSON</a></div>}
      <p className="table-note">JSON uses an array of flat objects, with one flow per object and the same required feature names. For PDF documents, open <a href="#assistant">AI report review</a>.</p>
      <p className="table-note">The example contains recorded test rows, not live traffic. Scanning uses the saved model and does not retrain it.</p>
    </section><section className="panel scan-history" aria-labelledby="history-title"><h2 id="history-title">Recent scans</h2><p>Saved in this workspace. Choose a scan to reopen its results.</p>
      <ErrorNotice error={historyError} />
      {!history.length && !setup.loading && !historyError && <p>No saved scans yet.</p>}
      <div className="history-list">{history.map(scan => <button type="button" key={scan.id} className={scan.id === scanId ? 'current' : ''} aria-pressed={scan.id === scanId} disabled={uploading} onClick={() => { setScanId(scan.id); setCompleted(null); }}><strong>{scan.filename}</strong><span>{number(scan.rows)} records · {scan.classifier}</span><small>{new Date(scan.created_at).toLocaleString()}</small></button>)}</div>
    </section></div>
    {scanId && <ScanResults key={scanId} id={scanId} />}
  </>;
}
