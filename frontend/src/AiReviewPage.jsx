import { useEffect, useRef, useState } from 'react';
import { getJson, postWithSession, reviewPdf } from './api.js';
import AiResult from './AiResult.jsx';

export default function AiReviewPage() {
  const [status, setStatus] = useState(null);
  const [key, setKey] = useState('');
  const [model, setModel] = useState('gemini-3.5-flash-lite');
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [consent, setConsent] = useState(false);
  const [language, setLanguage] = useState('English');
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const active = useRef(null);
  const running = useRef(false);
  useEffect(() => {
    const controller = new AbortController();
    getJson('/api/assistant/status', { signal: controller.signal }).then(value => {
      if (!controller.signal.aborted) { setStatus(value); setModel(value.model); }
    }).catch(error => { if (!controller.signal.aborted) setError(error); });
    return () => { controller.abort(); active.current?.abort(); };
  }, []);
  async function perform(action) {
    if (running.current) return;
    running.current = true; setBusy(true); setError(null); setMessage('');
    const controller = new AbortController(); active.current = controller;
    try { await action(controller); }
    catch (error) { if (!controller.signal.aborted) setError(error); }
    finally { running.current = false; if (!controller.signal.aborted) setBusy(false); }
  }
  function saveKey(event) {
    event.preventDefault(); const enteredKey = key; setKey('');
    perform(async controller => {
      const saved = await postWithSession('/api/assistant/config', { json: { api_key: enteredKey, model } }, { signal: controller.signal });
      if (!controller.signal.aborted) { setStatus(old => ({ ...old, ...saved })); setMessage('Key saved locally. The connection will be tested on your first explanation request.'); }
    });
  }
  function prepare(event) {
    event.preventDefault(); setPreview(null); setResult(null); setConsent(false);
    perform(async controller => {
      const value = await reviewPdf(file, {}, { signal: controller.signal });
      if (!controller.signal.aborted) setPreview(value);
    });
  }
  function analyze() {
    setResult(null);
    perform(async controller => {
      const value = await reviewPdf(file, { preview, language, consent }, { signal: controller.signal });
      if (!controller.signal.aborted) setResult(value);
    });
  }
  return <>
    <div className="page-heading"><div><p className="eyebrow">AI ASSISTANT</p><h1>AI report review</h1><p>Read a text PDF, review what will be shared, and request an explanation.</p></div></div>
    {error && <div className="notice error" role="alert">{error.message}{error.status === 401 && <p><a href="/login">Sign in</a></p>}</div>}
    {message && <p className="notice" role="status">{message}</p>}
    <section className="panel ai-panel"><h2>Gemini connection</h2>
      <p>{status ? (status.configured ? `Key configured · ${status.model}. API access and quota are checked when you request an explanation.` : 'No API key is configured. PDF preview and CSV/JSON scans work without it.') : 'Checking configuration…'}</p>
      {status?.local_setup ? <details open={!status.configured}><summary>Set up or replace the API key on this laptop</summary>
        <form onSubmit={saveKey}><label htmlFor="gemini-key">Gemini API key</label>
          <input id="gemini-key" type="password" autoComplete="off" value={key} disabled={busy} onChange={e => setKey(e.target.value)} required />
          <label htmlFor="gemini-model">Model</label><input id="gemini-model" value={model} disabled={busy} onChange={e => setModel(e.target.value)} required />
          <p className="table-note">The key is saved in this laptop's private project settings. It is never returned to the browser or included in GitHub. This is API usage under your Gemini account.</p>
          <p className="table-note">Need a key? Create your own in <a href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">Google AI Studio</a>. Free-tier access depends on your project and quota; this page does not enable billing.</p>
          <button type="submit" disabled={busy || !key.trim()}>Save key locally</button>
        </form></details> : status && <p className="table-note">Configure GEMINI_API_KEY in the server environment. Key entry is available only on the local laptop.</p>}
    </section>
    <section className="panel ai-panel"><h2>Preview a PDF report</h2>
      <p>Text PDFs: up to 4 MB, 20 pages and 18,000 extracted characters. Image-only scans and password-protected PDFs are not supported.</p>
      <p className="notice">PDF review summarizes document text. Traffic classification uses the numeric features in <a href="#scan">CSV or JSON flow files</a>.</p>
      <form onSubmit={prepare}><label htmlFor="report-pdf">PDF report</label><input id="report-pdf" type="file" accept=".pdf,application/pdf" disabled={busy} onChange={e => { setFile(e.target.files[0] || null); setPreview(null); setConsent(false); setResult(null); setError(null); }} />
        <button disabled={busy || !file} type="submit">Preview text locally</button></form>
      {busy && <p role="status">Processing your request…</p>}
      {preview && <><p>{preview.pages} pages · {preview.characters.toLocaleString()} extracted characters</p>
        {!!preview.empty_pages.length && <p className="notice">No readable text on pages {preview.empty_pages.join(', ')}. Their images and diagrams are not included.</p>}
        <div className="pdf-preview" tabIndex="0" aria-label="Extracted PDF text">{preview.sources.map(source => <section key={source.id}><h3>Page {source.id.slice(1)}</h3><pre className="pdf-page-text">{source.text}</pre></section>)}</div>
        <p className="table-note">Only the text above will be sent to Gemini. The original PDF is not uploaded to Gemini. This feature does not save the document or explanation on the server.</p>
        <p className="notice">Google may use free-tier inputs and responses to improve its products. Do not send personal or confidential text on the free tier. <a href="https://ai.google.dev/gemini-api/terms" target="_blank" rel="noreferrer">Data-use policy</a></p>
        <label htmlFor="review-language">Explanation language</label><select id="review-language" disabled={busy} value={language} onChange={e => setLanguage(e.target.value)}><option>English</option><option>Roman Urdu</option></select>
        <label className="ai-consent"><input type="checkbox" checked={consent} disabled={busy} onChange={e => setConsent(e.target.checked)} /> I have reviewed this text and agree to send it to Gemini for analysis.</label>
        <button type="button" disabled={busy || !consent || !status?.configured} onClick={analyze}>Analyze with Gemini</button>
      </>}
      {result && <AiResult result={result} />}
    </section>
  </>;
}
