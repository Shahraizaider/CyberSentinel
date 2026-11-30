"""Downloadable, self-contained PDF reports with measured results and caveats."""
import io
from datetime import datetime,timezone
from pathlib import Path
from xml.sax.saxutils import escape
import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,KeepTogether
from reportlab.graphics.shapes import Drawing,Rect,String,Line

TEAL=colors.HexColor('#168e80');INK=colors.HexColor('#142d36');MUTED=colors.HexColor('#5e737b')
FONTS=Path(reportlab.__file__).parent/'fonts'
for name,file in [('CS','Vera.ttf'),('CS-Bold','VeraBd.ttf')]:
    if name not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(name,str(FONTS/file)))
styles=getSampleStyleSheet()
styles.add(ParagraphStyle('CSBody',fontName='CS',fontSize=9,leading=14,textColor=INK,spaceAfter=9))
styles.add(ParagraphStyle('CSTitle',fontName='CS-Bold',fontSize=25,leading=31,textColor=INK,spaceAfter=16))
styles.add(ParagraphStyle('CSHeading',fontName='CS-Bold',fontSize=14,leading=19,textColor=TEAL,spaceBefore=14,spaceAfter=9))
styles.add(ParagraphStyle('CSCell',fontName='CS',fontSize=8,leading=11,textColor=INK))


def text(value):
    return escape(str(value).replace('\ufffd','-'))


def p(value,style='CSBody'):
    return Paragraph(text(value),styles[style])


def pct(value):
    return 'N/A' if value is None else f'{value*100:.2f}%'


def table(rows,widths):
    data=[[p(v,'CSCell') for v in row] for row in rows]
    result=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
    result.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e5f3ef')),
                               ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f5f8fa')]),
                               ('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),
                               ('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),8),
                               ('BOTTOMPADDING',(0,0),(-1,-1),8),
                               ('LINEBELOW',(0,0),(-1,0),.7,TEAL)]))
    return result


def bars(entries,unit='fraction',signed=False):
    entries=entries[:8];height=len(entries)*28+20;d=Drawing(505,height)
    maximum=max([abs(v) for _,v in entries]+[1e-10]);base=315 if signed else 190
    width=110 if signed else 250
    for i,(label,value) in enumerate(entries):
        y=height-28-i*28
        d.add(String(0,y+3,str(label)[:30],fontName='CS',fontSize=8,fillColor=INK))
        length=abs(value)/maximum*width
        x=base-length if signed and value<0 else base
        d.add(Rect(x,y,length,12,fillColor=colors.HexColor('#dd8174') if value<0 else TEAL,strokeColor=None))
        formatted=pct(value) if unit=='fraction' else f'{value:+.3f}'
        d.add(String(500,y+3,formatted,textAnchor='end',fontName='CS',fontSize=8,fillColor=MUTED))
    if signed:d.add(Line(base,10,base,height,strokeColor=colors.HexColor('#bdcdd0')))
    return d


def build(story,title):
    output=io.BytesIO()
    def footer(canvas,doc):
        canvas.saveState();canvas.setFillColor(MUTED);canvas.setFont('CS',8)
        canvas.drawString(44,27,'CyberSentinel | Recorded-flow research')
        canvas.drawRightString(A4[0]-44,27,f'{doc.page}')
        canvas.restoreState()
    doc=SimpleDocTemplate(output,pagesize=A4,rightMargin=44,leftMargin=44,topMargin=42,bottomMargin=45,
                          title=title,author='CyberSentinel',pageCompression=1)
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()


def experiment_pdf(bundle,evaluation=None):
    import engine
    m=bundle['metadata'];selected=m['operational_classifier'];model=m['models'][selected];alert=m['models']['Combined alerts']
    story=[p('CyberSentinel','CSTitle'),p('Detection experiment report','CSHeading'),
           p(f"Run {m['run_id']} | Trained {m['trained_at']} | Exported {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"),
           p(f"Active classifier: {selected}. Alert policy: {m['alert_policy']['name']}."),
           table([['Test flows','Attack recall','Attack precision','Benign false alarms'],
                  [f"{m['test_rows']:,}",pct(alert['recall']),pct(alert['precision']),f"{alert['fp']} ({pct(alert['false_alarm_rate'])})"]],[125,125,125,130]),
           Spacer(1,12),p(m['evaluation_note']),p('Model comparison','CSHeading'),
           table([['Model','Macro F1','Recall','Precision','False-alarm rate']]+
                 [[name,pct(v.get('macro_f1')),pct(v['recall']),pct(v['precision']),pct(v['false_alarm_rate'])] for name,v in m['models'].items()],[145,85,85,85,105]),
           p('Recall, precision and false-alarm rate refer to binary attack-versus-benign alerts. Macro F1 measures attack categories. False-alarm denominator is benign test flows.'),
           p('Data and split','CSHeading'),p(m['source']),p(m['split']),
           p(f"Scanned {m['scanned_rows']:,}; sampled {m['sampled_rows']:,}; retained {m['usable_rows']:,}. Train {m['train_rows']:,}, validation {m['validation_rows']:,}, test {m['test_rows']:,}. Features: {m['feature_count']}.")]
    story.extend([PageBreak(),p('Where the model succeeds and fails','CSTitle'),p('Per-class test results','CSHeading'),
                  table([['Class','Precision','Recall','F1','Support']]+[[label,pct(model['report'][label]['precision']),pct(model['report'][label]['recall']),pct(model['report'][label]['f1-score']),int(model['report'][label]['support'])] for label in m['labels']],[165,85,85,85,85]),
                  p(f'{selected} feature importance','CSHeading'),bars([(r['feature'],r['value']) for r in m['importance']]),
                  p('Global model importance is not causal evidence. Use the per-record explanation to inspect an individual decision.'),
                  PageBreak(),
                  p('Binary attack vs BENIGN confusion matrix','CSHeading'),
                  p('Attack is positive (Bot, DDoS or PortScan); BENIGN is negative. Rows are actual; columns are predicted.'),
                  table([['Actual / predicted','Attack (+)','BENIGN (-)'],
                         ['Attack (+)',f"{model['tp']} · TP",f"{model['fn']} · FN"],
                         ['BENIGN (-)',f"{model['fp']} · FP",f"{model['tn']} · TN"]],[169,168,168]),
                  p(f"Precision {pct(model['precision'])} = TP / (TP + FP); recall {pct(model['recall'])} = TP / (TP + FN)."),
                  p('Per-class confusion matrix','CSHeading')])
    n=len(m['labels']);width=505/(n+1)
    story.append(table([['Actual / predicted']+m['labels']]+[[label]+model['confusion'][i] for i,label in enumerate(m['labels'])],[width]*(n+1)))
    index=next((r['index'] for r in bundle['records'] if r['prediction']!='BENIGN'),0)
    ex=engine.explain(bundle,index);record=bundle['records'][index]
    story.extend([PageBreak(),p('A prediction, explained','CSTitle'),
                  p(f"Representative recorded test flow {record['id']}; predicted {ex['predicted_class']}; actual {record['actual']}."),
                  p(f"Model probability {pct(ex['probability'])}. SHAP unit: {ex['output_unit']}."),
                  bars([(t['feature'],t['value']) for t in ex['terms']],unit='score',signed=True),
                  p(f"Base {ex['base_value']:.5f} + all contributions {ex['sum_contributions']:.5f} = {ex['explained_output']:.5f}. The chart shows the eight largest contributions; the equation includes all features."),
                  p(ex['note']),p('Experimental limits','CSHeading')]+[p('- '+note) for note in m['limitations']])
    story.extend([p('Source','CSHeading'),p('CIC-IDS2017, Canadian Institute for Cybersecurity, University of New Brunswick. Public third-party Parquet mirror: bvsam/cic-ids-2017, revision 70bac6246d99cf046186a02e1cce6883e2ffe7ea.'),
                  p('I. Sharafaldin, A. H. Lashkari, A. A. Ghorbani. Toward Generating a New Intrusion Detection Dataset and Intrusion Traffic Characterization. ICISSP, 2018.')])
    if evaluation:
        story += evaluation_story(evaluation)
    return build(story,'CyberSentinel detection experiment')


def evaluation_story(result):
    story=[PageBreak(),p('Independent-day stress test','CSTitle'),p(result['design']),
           p(result['evaluation_note']),p(f"Evaluation {result['evaluation_id']} | Test rows {result['test_rows']:,}"),
           table([['Model','Attack recall','Precision','Benign false alarms']]+[[name,pct(v['recall']),pct(v['precision']),pct(v['false_alarm_rate'])] for name,v in result['models'].items()],[175,110,110,110]),
           p('Previously unseen attack categories','CSHeading'),p(', '.join(result['unseen_test_labels']) or 'None'),
           table([['Actual class','Test records','Alert recall']]+[[label,item['support'],pct(item['alert_rate'])] for label,item in result['per_class'].items()],[265,110,130]),
           p('Limitations','CSHeading')]
    story += [p('- '+value) for value in result['limitations']]
    return story


def scan_pdf(result):
    m=result['summary'];counts=m['counts']
    story=[p('CyberSentinel','CSTitle'),p('Flow scan report','CSHeading'),p(f"File: {m['filename']} | Format: {m.get('input_format','csv').upper()} | Scanned {m['created_at']}"),
           p(f"Model run {m['run_id']} | {m['classifier']} | {m['policy']}"),
           table([['Scanned records','Attack predictions','Review required','Benign'],
                  [m['rows'],counts.get('Attack predicted',0),counts.get('Review required',0),counts.get('Benign',0)]],[126,126,126,127]),
           p(f"Features {m['features']}; missing/non-finite cells imputed from training medians: {m['imputed_cells']}.") ,
           p('Labels, if present in the uploaded file, were ignored. These are model predictions; no accuracy or recall can be inferred for this scan without a separate ground-truth evaluation.'),
           p('Prediction distribution','CSHeading'),bars([(name,n/m['rows']) for name,n in sorted(m['prediction_mix'].items(),key=lambda pair:pair[1],reverse=True)]),
           p('First 25 flagged records','CSHeading')]
    flagged=[r for r in result['records'] if r['status']!='Benign'][:25]
    if flagged:story.append(table([['Record','Prediction','Probability','Status']]+[[r['id'],r['prediction'],pct(r['confidence']),r['status']] for r in flagged],[95,155,95,160]))
    else:story.append(p('No alerts triggered by the selected policy in this file. This does not prove the traffic is safe.'))
    story.append(p('Probabilities are uncalibrated. Feature names, capture method and units must match the training schema. Download the CSV results for every scanned row.'))
    return build(story,'CyberSentinel flow scan')
