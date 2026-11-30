'use strict';
const $ = (q) => document.querySelector(q);
const $$ = (q) => [...document.querySelectorAll(q)];
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = (v) => Number(v || 0).toLocaleString();
const pct = (v) => v == null ? 'N/A' : `${(v*100).toFixed(1)}%`;
const colors = ['#58b69e','#e39b8d','#d7b170','#8cacc9','#b8a3cf','#7bbabb'];
const remoteAccess = $('meta[name=remote-access]').content==='true';
let sharedReviews=[], reviewedView=false;
let summary=null, records=[], visibleCount=200, timer=null, page=0, filter='all', activeView='overview', loading=false, explanationRequest=0;
const names={scan:['Scan new traffic','Upload flow features, inspect predictions and export your findings.'],phone:['Phone access','Your private dashboard, available on Wi-Fi or mobile data.'],overview:['Security overview','A clearer view of recorded traffic and the signals that matter.'],alerts:['Alert inbox','Review model findings, inspect the evidence and record your review.'],models:['Model comparison','Measured performance on the same held-out test records.'],training:['Training lab','Build a reproducible experiment from your network-flow data.'],dataset:['Dataset & method','Know where your data comes from and how the experiment works.']};
const token = $('meta[name=session-token]').content;

async function api(url,options={}) {
  const response=await fetch(url,options); const data=await response.json();
  if(response.status===401&&data.login_required){location.assign('/login');throw new Error('Please sign in again.')}
  if(!response.ok) throw new Error(data.error||`Request failed (${response.status})`);
  return data;
}
function toast(message){$('#toast').textContent=message;$('#toast').hidden=false;setTimeout(()=>$('#toast').hidden=true,6500)}
function badge(record){const cls=record.status==='Benign'?'benign':record.status==='Review required'?'review':'attack';return `<span class="badge ${cls}">${esc(record.status)}</span>`}
function chooseView(view){
  if(!names[view])return; activeView=view;
  $$('.view').forEach(el=>el.hidden=el.id!==`view-${view}`);
  $$('.nav-item').forEach(el=>el.classList.toggle('active',el.dataset.view===view));
  $('#page-title').textContent=names[view][0];$('#page-description').textContent=names[view][1];
  $('#breadcrumb').textContent=view==='overview'?'Overview':names[view][0];
  history.replaceState(null,'',`#${view}`);
  $$('.nav-item').forEach(el=>el.setAttribute('aria-current',el.dataset.view===view?'page':'false'));
  $('#empty-state').hidden=!!summary||view==='training'||view==='dataset'||view==='phone';
  if(!summary&&view!=='training'&&view!=='dataset'&&view!=='phone')$(`#view-${view}`).hidden=true;
  if(view==='scan'&&window.renderScan)window.renderScan();if(view==='phone')renderPhone();if(view==='alerts')renderAlerts();if(view==='models'){renderModels();if(window.renderEvaluation)window.renderEvaluation();}if(view==='dataset')renderDataset();
}
document.addEventListener('click',event=>{const button=event.target.closest('[data-view]');if(button)chooseView(button.dataset.view)});

function paintOverview(){
  const current=records.slice(0,visibleCount);
  const attacks=current.filter(r=>r.status==='Attack predicted').length;
  const reviews=current.filter(r=>r.status==='Review required').length;
  $('#stat-flows').textContent=num(current.length);$('#stat-attacks').textContent=num(attacks);
  $('#stat-review').textContent=num(reviews);$('#stat-benign').textContent=num(current.length-attacks-reviews);
  $('#replay-position').textContent=`${num(current.length)} / ${num(records.length)} flows`;
  $('#nav-alerts').textContent=num(records.filter(r=>r.status!=='Benign').length);
  paintChart(current);paintMix(current);renderTable();
}
function paintChart(current){
  const groups=[];const recent=current.slice(-400);
  for(let i=0;i<recent.length;i+=20){const batch=recent.slice(i,i+20);groups.push([batch.filter(r=>r.status==='Benign').length,batch.filter(r=>r.status==='Attack predicted').length,batch.filter(r=>r.status==='Review required').length])}
  let svg='<svg viewBox="0 0 640 168" preserveAspectRatio="none" aria-hidden="true">';
  for(let y=12;y<160;y+=36)svg+=`<line x1="0" x2="640" y1="${y}" y2="${y}" stroke="#edf2f3" stroke-dasharray="3 4"/>`;
  const slots=Math.max(groups.length,20), width=640/slots;
  groups.forEach((values,i)=>{let y=156;values.forEach((v,k)=>{const h=v/20*140;y-=h;svg+=`<rect x="${i*width+6}" y="${y}" width="${width-12}" height="${Math.max(0,h-1)}" rx="2" fill="${['#72bda8','#e9a79c','#dfc187'][k]}"/>`})});
  if(!current.length)svg+='<text x="320" y="88" text-anchor="middle" fill="#9aacb2" font-size="12">Start replay to see recorded flows</text>';
  $('#traffic-chart').innerHTML=svg+'</svg>';
}
function paintMix(current){
  const counts={};current.forEach(r=>counts[r.prediction]=(counts[r.prediction]||0)+1);
  const entries=Object.entries(counts).sort((a,b)=>b[1]-a[1]);let offset=0;
  const gradient=entries.map(([name,count],i)=>{const start=offset;offset+=100*count/current.length;return `${colors[i%colors.length]} ${start}% ${offset}%`});
  $('#mix-donut').style.background=gradient.length?`conic-gradient(${gradient.join(',')})`:'#edf3f3';
  $('#mix-total').textContent=num(current.length);
  $('#mix-legend').innerHTML=entries.length?entries.slice(0,6).map(([name,count],i)=>`<div class="mix-row"><span><i class="legend-dot" style="background:${colors[i%colors.length]}"></i>${esc(name==='BENIGN'?'Benign':name)}</span><b>${pct(count/current.length)}</b></div>`).join(''):'<p class="muted">No flows yet</p>';
}
function filteredRecords(){
  const query=$('#flow-search').value.trim().toLowerCase();
  return records.slice(0,visibleCount).reverse().filter(r=>(filter==='all'||(filter==='alerts'?r.status!=='Benign':r.status==='Benign'))&&(!query||`${r.id} ${r.prediction} ${r.status}`.toLowerCase().includes(query)));
}
function renderTable(){
  const rows=filteredRecords();page=Math.min(page,Math.max(0,Math.ceil(rows.length/8)-1));const shown=rows.slice(page*8,page*8+8);
  $('#flow-count').textContent=num(rows.length);
  $('#active-classifier').textContent=summary?.operational_classifier||'Selected classifier';
  $('#flows-body').innerHTML=shown.map(r=>`<tr data-index="${r.index}"><td class="flow-id">${r.id}</td><td class="prediction">${esc(r.prediction==='BENIGN'?'Benign':r.prediction)}</td><td><div class="probability"><div class="prob-track"><div class="prob-fill" style="width:${r.confidence*100}%"></div></div>${pct(r.confidence)}</div></td><td><span class="signal ${r.isolation_flag||r.autoencoder_flag?'flag':''}">${r.isolation_flag&&r.autoencoder_flag?'IF + Autoencoder':r.isolation_flag?'Isolation Forest':r.autoencoder_flag?'Autoencoder':'Within thresholds'}</span></td><td>${badge(r)}</td><td><button class="icon-button" aria-label="Inspect ${r.id}" data-inspect="${r.index}">↗</button></td></tr>`).join('')||'<tr><td colspan="6" class="empty-row">No matching flows. Change the filter or start replay.</td></tr>';
  $('#table-range').textContent=rows.length?`Showing ${page*8+1}–${Math.min(page*8+8,rows.length)} of ${num(rows.length)} flows`:'0 flows';
  $('#previous-page').disabled=page===0;$('#next-page').disabled=(page+1)*8>=rows.length;
}
$$('[data-filter]').forEach(button=>button.addEventListener('click',()=>{filter=button.dataset.filter;page=0;$$('[data-filter]').forEach(b=>b.classList.toggle('active',b===button));renderTable()}));
$('#flow-search').addEventListener('input',()=>{page=0;renderTable()});
$('#previous-page').onclick=()=>{page--;renderTable()};$('#next-page').onclick=()=>{page++;renderTable()};
function pause(){clearInterval(timer);timer=null;$('#play-replay').textContent='▶ Start replay';$('.replay-strip').classList.remove('running')}
$('#play-replay').onclick=()=>{if(timer){pause();return}if(!records.length)return;if(visibleCount>=records.length)visibleCount=0;$('#play-replay').textContent='Ⅱ Pause replay';$('.replay-strip').classList.add('running');timer=setInterval(()=>{visibleCount=Math.min(records.length,visibleCount+Number($('#replay-speed').value));paintOverview();if(visibleCount>=records.length)pause()},1000)};
$('#show-all-flows').onclick=()=>{pause();visibleCount=records.length;page=0;paintOverview()};
$('#restart-replay').onclick=()=>{pause();visibleCount=0;page=0;paintOverview()};

async function syncReviews(){
  if(!summary)return;
  const result=await api('/api/reviews');
  if(result.run_id===summary.run_id){sharedReviews=result.reviewed;if(activeView==='alerts')renderAlerts()}
}
function renderAlerts(){
  if(!summary)return;const all=records.filter(r=>r.status!=='Benign');const done=new Set(sharedReviews);
  const pending=all.filter(r=>!done.has(r.id));const selected=all.filter(r=>reviewedView===done.has(r.id));
  $('#review-pending').className=`button ${reviewedView?'secondary':'primary'} small`;
  $('#review-done').className=`button ${reviewedView?'primary':'secondary'} small`;
  $('#alerts-content').innerHTML=`<div class="notice">${num(pending.length)} pending · ${num(all.length-pending.length)} reviewed · all ${num(records.length)} test flows. Review marks sync with your laptop.</div>`+selected.slice(0,40).map(r=>`<article class="alert-row"><span class="alert-symbol">◈</span><div class="alert-main"><h3>${esc(r.prediction==='BENIGN'?'Unusual behavior for review':r.prediction)} <span class="flow-id">${r.id}</span></h3><p>${esc(summary.operational_classifier)} probability ${pct(r.confidence)}${r.isolation_flag||r.autoencoder_flag?' · anomaly signal present':''}</p></div>${badge(r)}<button class="button secondary small" data-inspect="${r.index}">Investigate ↗</button><button class="button secondary small" data-reviewed="${r.id}" data-value="${!reviewedView}">${reviewedView?'Undo review':'Mark reviewed'}</button></article>`).join('')+(selected.length>40?'<p class="fine-print">Showing the first 40 records in this list.</p>':!selected.length?'<div class="panel empty-state"><h2>No alerts in this list</h2><p>Switch tabs to see pending or reviewed findings.</p></div>':'');
}
$('#review-pending').onclick=()=>{reviewedView=false;renderAlerts()};
$('#review-done').onclick=()=>{reviewedView=true;renderAlerts()};
document.addEventListener('click',async event=>{const el=event.target.closest('[data-reviewed]');if(!el)return;el.disabled=true;try{const result=await api('/api/reviews',{method:'POST',headers:{'X-Session-Token':token,'Content-Type':'application/json'},body:JSON.stringify({run_id:summary.run_id,id:el.dataset.reviewed,reviewed:el.dataset.value==='true'})});sharedReviews=result.reviewed;renderAlerts();toast('Review synced across devices.')}catch(error){el.disabled=false;toast(error.message)}});
function metricCard(label,value,caption){return `<div><small>${label}</small><strong>${value}</strong><p>${caption}</p></div>`}
function renderModels(){
  if(!summary)return;const m=summary.models;const selected=summary.operational_classifier;const policy=summary.alert_policy;
  const roles={'Random Forest':selected==='Random Forest'?'Selected classifier · Tree SHAP':'Comparison classifier','XGBoost':selected==='XGBoost'?'Selected classifier · Tree SHAP':'Comparison classifier','Isolation Forest':'Anomaly detector · BENIGN training only','Autoencoder':'Neural reconstruction · BENIGN training only','Combined alerts':policy?.name||'Legacy combined rule'};
  let table=Object.entries(m).map(([name,v])=>`<tr><td><div class="model-name">${name}</div><div class="model-role">${roles[name]}</div></td><td>${v.macro_f1==null?'—':pct(v.macro_f1)}</td><td>${pct(v.precision)}</td><td>${pct(v.recall)}</td><td>${pct(v.f1)}</td><td>${pct(v.false_alarm_rate)}</td></tr>`).join('');
  const max=summary.importance[0]?.value||1;
  let matrix='<table><thead><tr><th>Actual ↓ / Predicted →</th>'+summary.labels.map(l=>`<th>${esc(l)}</th>`).join('')+'</tr></thead><tbody>';
  m[selected].confusion.forEach((row,i)=>matrix+=`<tr><th>${esc(summary.labels[i])}</th>${row.map((v,j)=>`<td class="${v?(i===j?'good':'bad'):''}">${num(v)}</td>`).join('')}</tr>`);matrix+='</tbody></table>';
  $('#models-content').innerHTML=`<div class="metric-highlight">${metricCard(`${esc(selected)} macro F1`,pct(m[selected].macro_f1),`${num(summary.test_rows)} held-out test flows`)}${metricCard('Additional attacks flagged',num(summary.added_attack_detections),'Enabled anomaly signals beyond the selected classifier')}${metricCard('Additional false alarms',num(summary.added_false_alarms),'Benign test records newly flagged')}</div><article class="panel"><div class="panel-header"><div><h2>Model evaluation</h2><p>Precision, recall, F1 and false alarms below use binary attack-vs-benign alerts.</p></div><span class="subtle-tag">Same test split</span></div><div class="table-scroll"><table><thead><tr><th>MODEL</th><th>MULTICLASS F1</th><th>PRECISION</th><th>RECALL</th><th>BINARY F1</th><th>FALSE ALARMS</th></tr></thead><tbody>${table}</tbody></table></div><div class="method-notes">Validation macro-F1 winner: <strong>${esc(summary.validation_winner)}</strong>. Predictions and Tree SHAP use <strong>${esc(selected)}</strong>. Alert policy: <strong>${esc(policy?.name)}</strong>. Added anomaly alerts must improve validation F1 while keeping validation false alarms at or below 0.5%.<br>False-alarm rate = benign records flagged / all benign test records.</div></article><div class="two-columns section-gap"><article class="panel"><div class="panel-header"><div><h2>${esc(selected)} feature importance</h2><p>Global model importance · use SHAP for a single flow</p></div></div><div class="chart-list">${summary.importance.slice(0,8).map(v=>`<div class="importance-row"><span>${esc(v.feature)}</span><div class="importance-track"><div class="importance-fill" style="width:${100*v.value/max}%"></div></div><span>${pct(v.value)}</span></div>`).join('')}</div></article><article class="panel"><div class="panel-header"><div><h2>Autoencoder learning curve</h2><p>${summary.autoencoder.layers.join(' → ')} · ${summary.autoencoder.epochs} epochs</p></div></div><div id="loss-chart" class="loss-chart"></div><div class="method-notes">Training reconstruction loss. The final threshold comes from the 99th percentile of separate benign validation errors.${summary.autoencoder.warnings.length?`<p>${esc(summary.autoencoder.warnings.join(' '))}</p>`:''}</div></article></div><article class="panel section-gap"><div class="panel-header"><div><h2>${esc(selected)} confusion matrix</h2><p>Rows: actual label · columns: predicted label · held-out test set</p></div></div><div class="confusion">${matrix}</div></article><article class="panel section-gap"><div class="panel-header"><h2>Per-class precision and recall</h2></div><div class="table-scroll"><table><thead><tr><th>CLASS</th><th>PRECISION</th><th>RECALL</th><th>F1</th><th>TEST SUPPORT</th></tr></thead><tbody>${summary.labels.map(label=>{const r=m[selected].report[label];return `<tr><td>${esc(label)}</td><td>${pct(r.precision)}</td><td>${pct(r.recall)}</td><td>${pct(r['f1-score'])}</td><td>${num(r.support)}</td></tr>`}).join('')}</tbody></table></div></article><div class="notice soft section-gap">${esc(summary.evaluation_note||'These are results for a sampled historical benchmark.')} A random row split can share capture conditions and does not establish performance on unseen days or real networks.</div>`;
  const selectedMetrics=m[selected];
  const perClassPanel=Array.from($('#models-content').querySelectorAll('.panel.section-gap')).find(panel=>panel.querySelector('.confusion'));
  if(perClassPanel){
    perClassPanel.querySelector('h2').textContent=`${selected} per-class confusion matrix`;
    const binaryPanel=document.createElement('article');binaryPanel.className='panel section-gap';
    binaryPanel.innerHTML=`<div class="panel-header"><div><h2>${esc(selected)} Attack vs BENIGN confusion matrix</h2><p>Attack is positive; BENIGN is negative · actual rows, predicted columns · held-out test set.</p></div></div><div class="confusion"><table><thead><tr><th>Actual ↓ / Predicted →</th><th>Attack (+)</th><th>BENIGN (−)</th></tr></thead><tbody><tr><th>Attack (+)</th><td class="good">${num(selectedMetrics.tp)} · TP</td><td class="bad">${num(selectedMetrics.fn)} · FN</td></tr><tr><th>BENIGN (−)</th><td class="bad">${num(selectedMetrics.fp)} · FP</td><td class="good">${num(selectedMetrics.tn)} · TN</td></tr></tbody></table></div><div class="method-notes">Attack includes Bot, DDoS and PortScan. Precision = TP / (TP + FP): ${pct(selectedMetrics.precision)} of predicted attacks were attacks. Recall = TP / (TP + FN): ${pct(selectedMetrics.recall)} of actual attacks were detected.</div>`;
    perClassPanel.before(binaryPanel);
  }
  const loss=summary.autoencoder.loss,maxLoss=Math.max(...loss,1e-10);
  $('#loss-chart').innerHTML=`<svg viewBox="0 0 480 150" preserveAspectRatio="none"><line x1="0" y1="145" x2="480" y2="145" stroke="#e6eeeb"/><polyline fill="none" stroke="#63b39b" stroke-width="2" points="${loss.map((v,i)=>`${i/Math.max(1,loss.length-1)*475},${140-v/maxLoss*125}`).join(' ')}"/></svg>`;
}
async function renderDataset(){
  try{const d=await api('/api/dataset');
    $('#dataset-content').innerHTML=`<div class="two-columns"><article class="panel padded"><div class="eyebrow">DATA PROVENANCE</div><h2>CIC-IDS2017 · Friday captures</h2><p class="muted">Labeled network-flow features from a public research dataset.</p>${d.files.map(f=>`<div class="dataset-file"><span>${esc(f.name)}</span><small>${(f.size/1024/1024).toFixed(1)} MB</small></div>`).join('')||'<p>Training captures are stored on the laptop. The hosted model contains recorded evaluation results.</p>'}<dl class="meta-list"><dt>Original dataset</dt><dd><a class="source-link" href="https://www.unb.ca/cic/datasets/ids-2017.html" target="_blank" rel="noreferrer">Canadian Institute for Cybersecurity, UNB ↗</a></dd><dt>Public Parquet mirror</dt><dd><a class="source-link" href="https://huggingface.co/datasets/bvsam/cic-ids-2017" target="_blank" rel="noreferrer">bvsam/cic-ids-2017 on Hugging Face ↗</a></dd><dt>Pinned mirror revision</dt><dd>${esc(d.source.revision||'Pending')}</dd><dt>Local data folder</dt><dd>${esc(d.location)}</dd><dt>Project folder</dt><dd>${esc(d.project_location)}</dd></dl><p class="fine-print">Third-party conversion; not independently verified against original archive bytes.</p></article><article class="panel padded"><div class="eyebrow">EXPERIMENT RECORD</div><h2>${summary?'Current training run':'No training run yet'}</h2>${summary?`<dl class="meta-list"><dt>Source</dt><dd>${esc(summary.source)}</dd><dt>Rows scanned / sampled / retained</dt><dd>${num(summary.scanned_rows)} / ${num(summary.sampled_rows)} / ${num(summary.usable_rows)}</dd><dt>Train / validation / test</dt><dd>${num(summary.train_rows)} / ${num(summary.validation_rows)} / ${num(summary.test_rows)}</dd><dt>Numeric features</dt><dd>${summary.feature_count}</dd><dt>Duplicates or conflicting records removed</dt><dd>${num(summary.duplicates_or_conflicts_removed)}</dd><dt>Excluded rare classes (&lt;15 sampled records)</dt><dd>${esc(Object.keys(summary.excluded_rare_classes).length?JSON.stringify(summary.excluded_rare_classes):'None')}</dd><dt>Trained / duration / seed</dt><dd>${esc(summary.trained_at)} · ${summary.seconds}s · 42</dd></dl>`:'<p class="muted">Train the models to see the experiment record here.</p>'}</article></div><article class="panel section-gap"><div class="panel-header"><h2>What this prototype measures</h2></div><div class="method-notes"><ul><li>Random Forest and XGBoost learn benign and known attack categories from labeled flow features.</li><li>Isolation Forest and the autoencoder fit only benign training records. Each anomaly threshold is the 99th percentile on benign validation data.</li><li>The classifier is selected by validation macro F1. Extra anomaly alerts require an improvement in validation binary F1 within a 0.5% false-alarm budget; otherwise anomaly signals remain informational.</li><li>Recorded replay shows held-out test records in sample order. There is no live packet capture, original-timing replay or automatic blocking.</li><li>Sampling and duplicate removal change class proportions. Historical benchmark scores do not establish zero-day detection.</li><li>Random row splits may share capture conditions. The Models page includes a separate day-held-out stress test. An external-dataset evaluation remains future work.</li><li>Source/destination IPs, source ports, timestamps and identifiers are excluded from training. Destination port remains a numeric feature.</li><li>SHAP explains model contributions, not causality. Probabilities are uncalibrated model outputs.</li></ul><p><strong>Citation:</strong> I. Sharafaldin, A. H. Lashkari, A. A. Ghorbani, “Toward Generating a New Intrusion Detection Dataset and Intrusion Traffic Characterization,” ICISSP, 2018.</p></div></article>`;
  }catch(error){toast(error.message)}
}
async function inspectFlow(index){
  const r=records[index];if(!r||!summary)return;const requestId=++explanationRequest;
  $('#detail-title').textContent=r.id;$('#flow-detail').innerHTML=`${badge(r)}<div class="detail-grid"><div><small>${esc(summary.operational_classifier)} prediction</small><strong>${esc(r.prediction)}</strong></div><div><small>Actual test label</small><strong>${esc(r.actual)}</strong></div><div><small>Model probability (uncalibrated)</small><strong>${pct(r.confidence)}</strong></div><div><small>${summary.operational_classifier==='XGBoost'?'Random Forest':'XGBoost'} comparison</small><strong>${esc(summary.operational_classifier==='XGBoost'?r.random_forest:r.xgboost)}</strong></div><div><small>Isolation score / threshold</small><strong>${r.isolation_score.toFixed(4)} / ${summary.thresholds.isolation.toFixed(4)}</strong></div><div><small>Reconstruction error / threshold</small><strong>${r.autoencoder_error.toFixed(4)} / ${summary.thresholds.autoencoder.toFixed(4)}</strong></div></div><h3>Why did ${esc(summary.operational_classifier)} predict this?</h3><div id="shap-content" class="loading">Calculating Tree SHAP contributions…</div><p class="detail-note">Actual labels are shown for evaluation only; the models do not receive them as input.</p>`;
  if(!$('#flow-dialog').open)$('#flow-dialog').showModal();
  try{const result=await api(`/api/explain/${index}?run=${encodeURIComponent(summary.run_id)}`);if(requestId!==explanationRequest)return;
    const max=Math.max(...result.terms.map(t=>Math.abs(t.value)),.000001);
    const score=result.output_unit==='raw model score';
    const format=v=>score?Number(v).toFixed(3):pct(v);
    $('#shap-content').className='';$('#shap-content').innerHTML=`<p class="detail-note">Contributions toward <strong>${esc(result.predicted_class)}</strong>. Green increases the ${score?'raw model score':'probability'}; coral decreases it.</p>${result.terms.map(t=>`<div class="explanation-row" title="Input value: ${esc(t.raw_value)}"><span>${esc(t.feature)}</span><div class="shap-track"><div class="shap-fill ${t.value<0?'negative':''}" style="width:${Math.abs(t.value)/max*100}%"></div></div><span class="shap-value">${t.value>=0?'+':''}${score?t.value.toFixed(3):(t.value*100).toFixed(2)+' pp'}</span></div>`).join('')}<div class="callout">Baseline ${format(result.base_value)} + contributions ${format(result.sum_contributions)} = ${format(result.explained_output)} ${score?'raw score':''}. Model probability: ${pct(result.probability)}.<p>${esc(result.note)}</p></div>`;
  }catch(error){if(requestId===explanationRequest){$('#shap-content').textContent=error.message;$('#shap-content').className='notice error'}}
}
document.addEventListener('click',event=>{const button=event.target.closest('[data-inspect]');const row=event.target.closest('tr[data-index]');if(button||row)inspectFlow(Number(button?.dataset.inspect??row.dataset.index))});
$('#close-dialog').onclick=()=>{$('#flow-dialog').close();explanationRequest++};
$('#flow-dialog').addEventListener('click',event=>{if(event.target===$('#flow-dialog')){$('#flow-dialog').close();explanationRequest++}});
$('#train-form').onsubmit=async event=>{event.preventDefault();$('#train-button').disabled=true;$('#training-progress').textContent='Starting experiment…';try{await api('/api/train',{method:'POST',headers:{'X-Session-Token':token},body:new FormData(event.target)});await refreshStatus()}catch(error){$('#training-progress').textContent=error.message;$('#train-button').disabled=false;toast(error.message)}};
async function loadRun(){
  if(loading)return;loading=true;
  try{pause();const s=await api('/api/summary');const f=await api('/api/flows');if(s.run_id!==f.run_id)return;
    summary=s;records=f.records;sharedReviews=[];await syncReviews();
    $('#run-snapshot').innerHTML=`<div><span class="eyebrow">ACTIVE DETECTION MODEL</span><strong>${esc(s.operational_classifier)} <span class="subtle-tag">Selected on validation</span></strong><p>${esc(s.alert_policy?.name||'Legacy policy')} · ${num(s.test_rows)} test flows</p></div><div class="snapshot-metrics"><span><b>${pct(s.models['Combined alerts'].recall)}</b>attack recall</span><span><b>${(s.models['Combined alerts'].false_alarm_rate*100).toFixed(2)}%</b>false alarms</span></div>`;
    visibleCount=Math.min(200,records.length);page=0;paintOverview();chooseView(activeView);
  }catch(error){toast(error.message)}finally{loading=false}
}
async function refreshStatus(){
  try{const s=await api('/api/status');$('#train-button').disabled=s.training||s.training_allowed===false;
    if(s.training_allowed===false)$('#training-progress').textContent='Train on the laptop, then publish the updated model.';
    $('#status-banner').className='notice'+(s.error?' error':'');
    $('#status-banner').textContent=s.training?`Training in progress · ${s.message}`:s.error?`Training error · ${s.error}`:s.ready?'Research mode · Recorded test data. Replay is not live network monitoring.':'Ready to train · Open Training lab to build your first models.';
    if(s.training_allowed!==false)$('#training-progress').textContent=s.training?s.message:s.error||s.message;
    $('#export-report').hidden=!s.ready;
    if(s.ready&&summary?.run_id!==s.run_id)await loadRun();
    else if(s.ready&&activeView==='alerts')await syncReviews();
    if(activeView==='phone')await renderPhone();
    if(!s.ready)chooseView(activeView);
  }catch(error){$('#status-banner').textContent='Local service is unavailable. Run START-CYBERSENTINEL.cmd to start it.';$('#status-banner').className='notice error'}
}
let phoneSnapshot='', phoneInfo=null;
async function renderPhone(){
  if(remoteAccess){$('#phone-content').innerHTML='<div class="notice">Manage this connection from the laptop dashboard.</div>';return}
  try{const data=await api('/api/access');phoneInfo=data;const signature=JSON.stringify(data);if(signature===phoneSnapshot)return;phoneSnapshot=signature;
    const active=['starting','connected','reconnecting'].includes(data.state);
    const usable=data.url&&data.state==='connected';
    $('#phone-content').innerHTML=`<div class="two-columns"><article class="panel padded"><div class="eyebrow">TAKE YOUR WORKSPACE WITH YOU</div><h2>Open CyberSentinel on your phone</h2><p class="muted">Use any Wi-Fi or mobile data connection. No app installation needed.</p><div class="notice ${data.state==='failed'?'error':''}">${esc(data.message)}</div>${usable?`<label class="field-label">Your HTTPS link</label><div class="copy-field"><input readonly aria-label="Phone link" value="${esc(data.url)}"><button class="button secondary small" data-copy="url">Copy link</button></div><label class="field-label" for="phone-password">Access password</label><div class="copy-field"><input id="phone-password" type="password" readonly value="${esc(data.password)}"><button class="button secondary small" id="reveal-password">Show</button><button class="button secondary small" data-copy="password">Copy</button></div><p class="fine-print">Keep this password private. Anyone with it can open this workspace.</p>`:''}<button class="button ${active?'secondary':'primary'}" data-phone-action="${active?'stop':'start'}">${active?'Stop phone access':'Start phone access →'}</button></article><article class="panel padded phone-instructions">${usable?`<img class="phone-qr" src="/api/access/qr?v=${encodeURIComponent(data.url)}" alt="QR code for your phone dashboard"><h2>Scan. Sign in. Investigate.</h2>`:'<div class="phone-illustration">▯</div><h2>Your dashboard goes with you.</h2>'}<ol><li>Start phone access on this laptop.</li><li>Scan the QR code with your phone camera, or open the copied link.</li><li>Enter the password shown here.</li></ol><div class="callout"><strong>Keep your laptop awake and online</strong><p>This is a temporary demo link. Stopping or restarting the connector can change the address. Closing a browser tab does not stop the server; use Stop phone access.</p></div></article></div>`;
  }catch(error){toast(error.message)}
}
document.addEventListener('click',async event=>{
  const button=event.target.closest('[data-phone-action]');if(button){button.disabled=true;try{await api(`/api/access/${button.dataset.phoneAction}`,{method:'POST',headers:{'X-Session-Token':token}});phoneSnapshot='';await renderPhone()}catch(error){button.disabled=false;toast(error.message)}}
  const copy=event.target.closest('[data-copy]');if(copy&&phoneInfo){try{await navigator.clipboard.writeText(phoneInfo[copy.dataset.copy]);toast(copy.dataset.copy==='url'?'Phone link copied.':'Password copied.')}catch{toast('Select and copy the text from the field.')}}
  if(event.target.id==='reveal-password'){const input=$('#phone-password');input.type=input.type==='password'?'text':'password';event.target.textContent=input.type==='password'?'Show':'Hide'}
});
if($('#sign-out'))$('#sign-out').onclick=async()=>{try{await api('/api/logout',{method:'POST',headers:{'X-Session-Token':token}});location.assign('/login')}catch(error){toast(error.message)}};
let savedTheme='';try{savedTheme=localStorage.getItem('cybersentinel-theme')||''}catch{}
if(savedTheme==='dark')document.documentElement.dataset.theme='dark';
$('#theme-toggle').onclick=()=>{const theme=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=theme;try{localStorage.setItem('cybersentinel-theme',theme)}catch{};$('#theme-toggle').setAttribute('aria-label',`Switch to ${theme==='dark'?'light':'dark'} theme`)};
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause();else refreshStatus()});
chooseView(names[location.hash.slice(1)]?location.hash.slice(1):'overview');
refreshStatus();setInterval(refreshStatus,5000);
