import { useEffect, useRef, useState } from 'react';
import { explainWithAI } from './api.js';
import AiResult from './AiResult.jsx';

export default function RecordAssistant({ scanId, row, summary }) {
  const [consent, setConsent] = useState(false);
  const [language, setLanguage] = useState('English');
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const active = useRef(null);
  useEffect(() => () => active.current?.abort(), []);
  async function explain() {
    if (active.current && !active.current.signal.aborted) return;
    const controller = new AbortController(); active.current = controller;
    setBusy(true); setError(null); setResult(null);
    try {
      const value = await explainWithAI(scanId, row, summary, language, consent, { signal: controller.signal });
      if (!controller.signal.aborted) setResult(value);
    } catch (error) { if (!controller.signal.aborted) setError(error); }
    finally { if (!controller.signal.aborted) { setBusy(false); active.current = null; } }
  }
  return <section className="record-assistant"><h3>Explain this result with Gemini</h3>
    <p>Send this record's saved prediction, model probability and up to eight displayed feature contributions. The AI explanation does not change the model result.</p>
    <p><a href="#assistant">Gemini setup and PDF review</a></p>
    <p className="table-note">Google may use free-tier inputs and responses for product improvement. Share only records suitable for that use. <a href="https://ai.google.dev/gemini-api/terms" target="_blank" rel="noreferrer">Data-use policy</a></p>
    <label>Language <select value={language} disabled={busy} onChange={e => setLanguage(e.target.value)}><option>English</option><option>Roman Urdu</option></select></label>
    <label className="ai-consent"><input type="checkbox" checked={consent} disabled={busy} onChange={e => setConsent(e.target.checked)} /> Send these selected record facts to Gemini.</label>
    <button type="button" disabled={busy || !consent} onClick={explain}>{busy ? 'Preparing explanation…' : 'Explain with Gemini'}</button>
    {error && <p className="notice error" role="alert">{error.message}</p>}
    {result && <AiResult result={result} />}
  </section>;
}
