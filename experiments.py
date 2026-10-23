"""Read-only access to the three reviewed research records; no training imports."""
import hashlib
import json

from flask import Response, jsonify

REPORTS = {
    'rf-cv': ('Random Forest', 'cv', 'rf-gridsearch-2026-10-15-verified.json',
              '8505a442dfc595977897fcb6af5b94170ec0aae8d27b2251946caa95fdf14753'),
    'xgb-cv': ('XGBoost', 'cv', 'xgb-gridsearch-2026-10-16-checked.json',
               'fc9f66129268537a9effeb57ff03ca5ff4fc283b9a7db34e84fc6050614890c6'),
    'validation': ('Frozen validation comparison', 'validation', 'validation-2026-10-23-checked.json',
                   'f413c7c4ef002fed9212c86c90114d4a5aed446bea6493e47229d2436c4c723e'),
}


def load_report(root, report_id):
    _, _, filename, expected = REPORTS[report_id]
    payload = (root / 'research/results' / filename).read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError('Recorded report checksum mismatch.')
    return json.loads(payload), payload


def present(report_id, report, active_run):
    title, kind, _, _ = REPORTS[report_id]
    protocol = report['protocol']
    result = {
        'id': report_id, 'title': title, 'kind': kind, 'status': 'available',
        'created_at_utc': report['created_at_utc'], 'reference_run_id': report['reference_run_id'],
        'matches_active_run': None if active_run is None else report['reference_run_id'] == active_run,
        'download_url': f'/api/experiments/{report_id}/report',
        'training_rows': protocol['outer_rows']['train'],
        'seconds': report['seconds'],
    }
    if kind == 'cv':
        result.update(candidate_count=report['configuration']['candidate_count'],
                      fold_count=len(protocol['folds']), fit_count=report['configuration']['total_fit_count'],
                      best=report['search']['best'], candidates=report['search']['candidates'],
                      delta_from_baseline=report['search']['cv_macro_f1_delta_from_baseline'])
    else:
        result.update(validation_rows=protocol['outer_rows']['validation'],
                      validation_class_counts=protocol['validation_class_counts'],
                      models=report['refitted_candidates'], decision=report['decision'],
                      saved_alert_policy=protocol['saved_alert_policy']['name'])
    return result


def install(app, root, state):
    @app.get('/api/experiments')
    def experiment_catalogue():
        bundle = state['bundle']
        active_run = bundle['metadata']['run_id'] if bundle else None
        records = []
        for report_id, (title, kind, _, _) in REPORTS.items():
            try:
                report, _ = load_report(root, report_id)
                records.append(present(report_id, report, active_run))
            except (OSError, ValueError, KeyError, TypeError):
                records.append({'id': report_id, 'title': title, 'kind': kind, 'status': 'unavailable',
                                'message': 'This recorded report is missing or could not be verified. Restore the published report and refresh.'})
        return jsonify(schema_version=1, active_run_id=active_run, experiments=records)

    @app.get('/api/experiments/<report_id>/report')
    def experiment_report(report_id):
        if report_id not in REPORTS:
            return jsonify(error='Unknown experiment.'), 404
        try:
            _, payload = load_report(root, report_id)
        except (OSError, ValueError):
            return jsonify(error='This recorded report is missing or could not be verified.'), 503
        return Response(payload, mimetype='application/json',
                        headers={'Content-Disposition': f'attachment; filename="{REPORTS[report_id][2]}"'})
