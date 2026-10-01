'use strict';
let scanId=null, scanPage=0, scanQuery='', scanFilter='all', scanRequest=0;

async function renderScan(){
  try{const result=await api('/api/scans');
    $('#scan-history').innerHTML=result.scans.length?result.scans.map(s=>`<button class="scan-history-item ${scanId===s.id?'selected':''}" data-open-scan="${esc(s.id)}"><strong>${esc(s.filename)}</strong><span>${num(s.rows)} rows · ${esc(s.classifier)}</span><small>${esc(new Date(s.created_at).toLocaleString())}</small></button>`).join(''):'<p class="muted scan-empty">No scans yet. Upload a CSV or download the recorded example.</p>';
    if(scanId)await loadScan();
  }catch(error){toast(error.message)}
}

async function loadScan(){
  if(!scanId)return;const id=++scanRequest;
  const params=new URLSearchParams({page:scanPage,q:scanQuery,filter:scanFilter});
  try{const result=await api(`/api/scans/${scanId}?${params}`);if(id!==scanRequest)return;
    scanPage=result.page;const s=result.summary;
    $('#scan-results').innerHTML=`<article class="panel"><div class="panel-header"><div><h2>${esc(s.filename)}</h2><p>${esc(s.classifier)} · model ${esc(s.run_id)} · ${num(s.rows)} scanned rows</p></div><div class="scan-downloads"><a class="button secondary small" href="/api/scans/${s.id}/export">CSV results</a><a class="button primary small" href="/api/scans/${s.id}/report">PDF report</a></div></div><div class="scan-summary"><span><b>${num(s.counts['Attack predicted'])}</b> attack predictions</span><span><b>${num(s.counts['Review required'])}</b> for review</span><span><b>${num(s.counts.Benign)}</b> benign</span></div><div class="notice soft">${esc(s.policy)} · ${num(s.imputed_cells)} cells imputed. No ground-truth labels were used; this scan has no measured accuracy.</div><div class="filter-bar"><select id="scan-filter" aria-label="Filter scan results"><option value="all" ${scanFilter==='all'?'selected':''}>All results</option><option value="alerts" ${scanFilter==='alerts'?'selected':''}>Alerts</option><option value="benign" ${scanFilter==='benign'?'selected':''}>Benign</option></select><form id="scan-search-form" class="search"><input id="scan-search" aria-label="Search scan results" type="search" value="${esc(scanQuery)}" placeholder="ID or prediction"><button class="button secondary small">Search</button></form></div><div class="table-scroll"><table><thead><tr><th>RECORD</th><th>PREDICTION</th><th>PROBABILITY</th><th>STATUS</th><th></th></tr></thead><tbody>${result.records.map(r=>`<tr><td class="flow-id">${esc(r.id)}</td><td>${esc(r.prediction)}</td><td>${pct(r.confidence)}</td><td>${badge(r)}</td><td><button class="button secondary small" data-scan-explain="${r.index}" aria-label="Explain scan record ${esc(r.id)}">Explain</button></td></tr>`).join('')||'<tr><td colspan="5">No matching records</td></tr>'}</tbody></table></div><div class="table-footer"><span>${num(result.total)} matches · page ${scanPage+1}</span><div><button id="scan-prev" class="button secondary small" ${scanPage===0?'disabled':''}>Previous</button><button id="scan-next" class="button secondary small" ${(scanPage+1)*25>=result.total?'disabled':''}>Next</button></div></div></article>`;
    $('#scan-prev').onclick=()=>{scanPage--;loadScan()};$('#scan-next').onclick=()=>{scanPage++;loadScan()};
    $('#scan-filter').onchange=event=>{scanFilter=event.target.value;scanPage=0;loadScan()};
    $('#scan-search-form').onsubmit=event=>{event.preventDefault();scanQuery=$('#scan-search').value;scanPage=0;loadScan()};
  }catch(error){toast(error.message)}
}

$('#scan-form').onsubmit=async event=>{event.preventDefault();const file=$('#scan-file').files[0];if(!file)return;
  if(file.size>10*1024*1024){toast('Choose a CSV of 10 MB or smaller.');return}
  $('#scan-button').disabled=true;$('#scan-progress').textContent='Checking features and running the trained models…';
  try{const result=await api('/api/scans',{method:'POST',headers:{'X-Session-Token':token},body:new FormData(event.target)});
    scanId=result.summary.id;scanPage=0;scanQuery='';scanFilter='all';await renderScan();$('#scan-progress').textContent=`Scan complete: ${num(result.summary.rows)} records. Results saved in this workspace.`;
  }catch(error){$('#scan-progress').textContent=error.message;toast(error.message)}finally{$('#scan-button').disabled=false}
};
$('#refresh-scans').onclick=renderScan;
document.addEventListener('click',async event=>{
  const open=event.target.closest('[data-open-scan]');if(open){scanId=open.dataset.openScan;scanPage=0;scanQuery='';scanFilter='all';await renderScan()}
  const explain=event.target.closest('[data-scan-explain]');if(!explain)return;
  const id=++explanationRequest;const selected=scanId;
  $('#detail-title').textContent=`Scan record ${Number(explain.dataset.scanExplain)+1}`;$('#flow-detail').innerHTML='<p class="loading">Calculating Tree SHAP…</p>';if(!$('#flow-dialog').open)$('#flow-dialog').showModal();
  try{const result=await api(`/api/scans/${selected}/explain/${explain.dataset.scanExplain}`);if(id!==explanationRequest||!$('#flow-dialog').open)return;
    const max=Math.max(...result.terms.map(t=>Math.abs(t.value)),1e-9);
    $('#flow-detail').innerHTML=`<h3>${esc(result.model)} predicts ${esc(result.predicted_class)}</h3><p>Model probability ${pct(result.probability)} · SHAP unit: ${esc(result.output_unit)}</p>${result.terms.map(t=>`<div class="explanation-row"><span>${esc(t.feature)}</span><div class="shap-track"><div class="shap-fill ${t.value<0?'negative':''}" style="width:${Math.abs(t.value)/max*100}%"></div></div><span class="shap-value">${t.value.toFixed(3)}</span></div>`).join('')}<div class="callout">Baseline ${result.base_value.toFixed(4)} + all contributions ${result.sum_contributions.toFixed(4)} = ${result.explained_output.toFixed(4)}.<p>${esc(result.note)}</p></div><p class="fine-print">No actual label is available for this uploaded record.</p>`;
  }catch(error){if(id===explanationRequest&&$('#flow-dialog').open)$('#flow-detail').textContent=error.message}
});

async function renderEvaluation(){
  try{const e=await api('/api/evaluation');if(!e.ready){$('#evaluation-content').innerHTML=`<div class="notice section-gap">${esc(e.message)}</div>`;return}
    $('#evaluation-content').innerHTML=`<article class="panel section-gap"><div class="panel-header"><div><div class="eyebrow">FULL-WEEK STRESS TEST</div><h2>Can the model transfer to another day?</h2><p>A separate evaluation model; the active dashboard model is unchanged.</p></div><span class="subtle-tag">${num(e.dataset_rows)} source rows</span></div><div class="method-notes"><p>${esc(e.design)}</p><p>${esc(e.evaluation_note)}</p><p><strong>${esc(e.classifier)}</strong> · ${esc(e.alert_policy.name)} · ${num(e.test_rows)} held-out test rows.</p></div><div class="table-scroll"><table><thead><tr><th>MODEL</th><th>ATTACK RECALL</th><th>PRECISION</th><th>FALSE ALARMS</th></tr></thead><tbody>${Object.entries(e.models).map(([name,m])=>`<tr><td>${esc(name)}</td><td>${pct(m.recall)}</td><td>${pct(m.precision)}</td><td>${pct(m.false_alarm_rate)}</td></tr>`).join('')}</tbody></table></div><div class="method-notes"><h3>Unseen categories: ${esc(e.unseen_test_labels.join(', ')||'None')}</h3><p>Alert recall measures whether an attack was flagged, not whether an unseen attack received the correct name.</p></div><div class="table-scroll"><table><thead><tr><th>ACTUAL CLASS</th><th>TEST SUPPORT</th><th>ALERT RATE</th></tr></thead><tbody>${Object.entries(e.per_class).map(([label,m])=>`<tr><td>${esc(label)}</td><td>${num(m.support)}</td><td>${pct(m.alert_rate)}</td></tr>`).join('')}</tbody></table></div><div class="method-notes"><ul>${e.limitations.map(note=>`<li>${esc(note)}</li>`).join('')}</ul></div></article>`;
  }catch(error){toast(error.message)}
}
if(activeView==='scan')renderScan();if(activeView==='models')renderEvaluation();
