export default function AiResult({ result }) {
  const { analysis, sources = [] } = result;
  return <section className="ai-result" aria-label="AI-generated explanation">
    <p className="notice">{result.notice}</p><p className="table-note">{result.provider} · {result.model} · {result.language} · {result.prompt_version}</p>
    <h3>Summary</h3><p>{analysis.summary}</p><h3>Findings from the supplied evidence</h3>
    <ul>{analysis.findings.map((finding, i) => <li key={i}><p>{finding.text}</p>
      <blockquote>{finding.quote}<cite>Source {finding.source_id}</cite></blockquote></li>)}</ul>
    <h3>Suggested review steps</h3><ol>{analysis.next_steps.map((text, i) => <li key={i}>{text}</li>)}</ol>
    <h3>Limitations</h3><ul>{analysis.limitations.map((text, i) => <li key={i}>{text}</li>)}</ul>
    <details><summary>Read the evidence sent to Gemini</summary>{sources.map(source => <div key={source.id}><h4>{source.id}</h4><p>{source.text}</p></div>)}</details>
  </section>;
}
