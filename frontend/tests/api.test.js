import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createScan, getExperiments, getJson, getOverview, getScanExplanation, getScanResults, validateScanFile, validatePdf, reviewPdf, explainWithAI, postWithSession } from '../src/api.js';
import { contribution, modelOutput, rawValue } from '../src/explanation.js';

const response = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

test('JSON flow files use the existing authenticated scan endpoint', async () => {
  const file = new File(['[{"feature":1}]'], 'traffic.JSON');
  const result = await createScan(file, { fetcher: async (path, options) => {
    if (path === '/api/session') return response({ csrf_token: 'token' });
    assert.equal(path, '/api/scans'); assert.equal(options.body.get('file').name, 'traffic.JSON');
    return response({ summary: { input_format: 'json' } }, 201);
  }});
  assert.equal(result.summary.input_format, 'json');
  assert.throws(() => validateScanFile(new File(['pdf'], 'report.pdf')), /CSV or JSON/);
});

test('PDF preview and analysis have explicit consent and matching file identities', async () => {
  const file = new File(['%PDF-test'], 'report.pdf'); const calls = [];
  const fetcher = async (path, options) => {
    calls.push(path);
    if (path === '/api/session') return response({ csrf_token: 'token' });
    assert.equal(options.headers['X-Session-Token'], 'token');
    if (path.endsWith('/analyze')) { assert.equal(options.body.get('consent'), 'true'); assert.equal(options.body.get('sha256'), 'hash'); }
    return response({ sha256: 'hash', sources: [] });
  };
  const preview = await reviewPdf(file, {}, { fetcher });
  await assert.rejects(reviewPdf(file, { preview }, { fetcher }), /Confirm/);
  assert.equal(calls.length, 2);
  await reviewPdf(file, { preview, consent: true }, { fetcher });
  assert.equal(calls.at(-1), '/api/assistant/pdf/analyze');
});

test('PDF size/type checks happen before any network request', async () => {
  let fetched = false;
  await assert.rejects(reviewPdf(new File(['text'], 'report.txt'), {}, { fetcher: () => { fetched = true; } }), /PDF/);
  assert.throws(() => validatePdf({ name: 'big.pdf', size: 4 * 1024 * 1024 + 1 }), /4 MB/);
  assert.equal(fetched, false);
});

test('AI scan explanations reject identity mismatches and require consent', async () => {
  const row = { index: 0, id: 'SCAN-00001', prediction: 'BENIGN' }; const summary = { run_id: 'run-a' };
  const payload = { scan_id: 'scan-a', record_index: 0, record_id: row.id, run_id: 'run-a', predicted_class: 'BENIGN' };
  let count = 0;
  const fetcher = async (path, options) => {
    count++;
    if (path === '/api/session') return response({ csrf_token: 'token' });
    assert.equal(JSON.parse(options.body).consent, true);
    return response(payload);
  };
  await assert.rejects(explainWithAI('scan-a', row, summary, 'English', false, { fetcher }), /confirm/);
  assert.equal(count, 0);
  await explainWithAI('scan-a', row, summary, 'English', true, { fetcher });
  payload.record_id = 'wrong';
  await assert.rejects(explainWithAI('scan-a', row, summary, 'English', true, { fetcher }), error => error.status === 409);
});

test('missing CSRF token prevents API-key configuration from being submitted', async () => {
  const paths = [];
  await assert.rejects(postWithSession('/api/assistant/config', { json: { api_key: 'fake' } }, {
    fetcher: async path => { paths.push(path); return response({}); },
  }), error => error.status === 403);
  assert.deepEqual(paths, ['/api/session']);
});

test('hosted upload limit is checked before sending a multipart request', async () => {
  const file = { name: 'flows.csv', size: 5 * 1024 * 1024 };
  let calls = 0;
  await assert.rejects(createScan(file, { fetcher: async (path, options) => {
    calls++;
    assert.equal(path, '/api/session');
    assert.equal(options.method, undefined);
    return response({ csrf_token: 'session-token', scan_max_bytes: 4 * 1024 * 1024 });
  } }), /4 MB/);
  assert.equal(calls, 1);
  assert.doesNotThrow(() => validateScanFile(file));
});

const selectedRow = { index: 26, id: 'SCAN-00027', prediction: 'Bot' };
const selectedSummary = { run_id: 'run-a', classifier: 'XGBoost' };
const explanation = { scan_id: 'scan-a', record_index: 26, record_id: 'SCAN-00027', run_id: 'run-a',
  predicted_class: 'Bot', model: 'XGBoost', output_unit: 'raw model score', terms: [] };

test('flow explanations use the original record index and forward cancellation without a POST', async () => {
  const controller = new AbortController();
  const result = await getScanExplanation('scan-a', selectedRow, selectedSummary, { signal: controller.signal, fetcher: async (path, options) => {
    assert.equal(path, '/api/scans/scan-a/explain/26');
    assert.equal(options.method, undefined);
    assert.equal(options.signal, controller.signal);
    assert.equal(options.credentials, 'same-origin');
    return response(explanation);
  } });
  assert.equal(result.record_id, 'SCAN-00027');
});

test('mismatched scan record, run, prediction or model cannot become a displayed explanation', async () => {
  for (const key of ['scan_id', 'record_index', 'record_id', 'run_id', 'predicted_class', 'model']) {
    await assert.rejects(getScanExplanation('scan-a', selectedRow, selectedSummary, {
      fetcher: async () => response({ ...explanation, [key]: 'wrong' }),
    }), error => error.status === 409);
  }
});

test('explanation errors preserve stale-run/auth status and invalid row indices do not fetch', async () => {
  for (const status of [401, 409, 404, 503]) {
    await assert.rejects(getScanExplanation('scan-a', selectedRow, selectedSummary, {
      fetcher: async () => response({ error: 'Scan the CSV again.' }, status),
    }), error => error.status === status);
  }
  let fetched = false;
  for (const index of [-1, .5, '26']) {
    await assert.rejects(getScanExplanation('scan-a', { ...selectedRow, index }, selectedSummary, {
      fetcher: async () => { fetched = true; return response(explanation); },
    }), error => error.status === 400);
  }
  assert.equal(fetched, false);
});

test('unsupported explanation units fail instead of labelling a raw score as probability', async () => {
  await assert.rejects(getScanExplanation('scan-a', selectedRow, selectedSummary, {
    fetcher: async () => response({ ...explanation, output_unit: 'accuracy' }),
  }), error => error.status === 502);
});

test('SHAP formatting separates raw outputs, probability and percentage-point contributions', () => {
  assert.equal(contribution(.25, 'raw model score'), '+0.250');
  assert.equal(contribution(-.25, 'raw model score'), '-0.250');
  assert.equal(contribution(.25, 'probability'), '+25.00 pp');
  assert.equal(contribution(-.25, 'probability'), '-25.00 pp');
  assert.equal(modelOutput(.25, 'probability'), '25.00%');
  assert.equal(modelOutput(.25, 'raw model score'), '0.250');
  assert.equal(rawValue(null), 'Missing (imputed)');
  assert.equal(rawValue(0), '0');
  assert.equal(contribution(NaN, 'raw model score'), '—');
});

test('experiment history loads in one authenticated request without needing an active model', async () => {
  const controller = new AbortController();
  const data = await getExperiments({ signal: controller.signal, fetcher: async (path, options) => {
    assert.equal(path, '/api/experiments');
    assert.equal(options.credentials, 'same-origin');
    assert.equal(options.signal, controller.signal);
    assert.equal(options.method, undefined);
    return response({ schema_version: 1, active_run_id: null, experiments: [{ id: 'validation', status: 'available' }] });
  } });
  assert.equal(data.active_run_id, null);
  assert.equal(data.experiments[0].id, 'validation');
});

test('an incompatible experiment response fails visibly instead of supplying empty metrics', async () => {
  for (const payload of [null, {}, { schema_version: 2, experiments: [] }, { schema_version: 1, experiments: {} }]) {
    await assert.rejects(getExperiments({ fetcher: async () => response(payload) }), error => error.status === 502);
  }
});

test('experiment authentication and service failures retain the actionable error', async () => {
  await assert.rejects(getExperiments({ fetcher: async () => response({}, 401) }), error => error.status === 401);
  await assert.rejects(getExperiments({ fetcher: async () => response({ error: 'Reports unavailable' }, 503) }), /Reports unavailable/);
});

test('an unloaded service does not request or fabricate model metrics', async () => {
  const paths = [];
  const data = await getOverview({ fetcher: async path => { paths.push(path); return response({ ready: false }); } });
  assert.deepEqual(paths, ['/api/status']);
  assert.equal(data.summary, null);
});
test('the overview uses matching saved-run responses and same-origin credentials', async () => {
  const data = await getOverview({ fetcher: async (path, options) => {
    assert.equal(options.credentials, 'same-origin');
    return response(path === '/api/status' ? { ready: true, run_id: 'run-a' } : { run_id: 'run-a', test_rows: 42 });
  } });
  assert.equal(data.summary.test_rows, 42);
});
test('a model changed between requests produces an error rather than mixed metrics', async () => {
  await assert.rejects(getOverview({ fetcher: async path => response(path === '/api/status' ? { ready: true, run_id: 'old' } : { run_id: 'new' }) }), error => error.status === 409);
});
test('authentication expiry remains a sign-in error even for a non-JSON response', async () => {
  await assert.rejects(getJson('/api/status', { fetcher: async () => new Response('Sign in', { status: 401 }) }), error => error.status === 401);
});
test('HTML returned in place of the API is rejected', async () => {
  await assert.rejects(getJson('/api/status', { fetcher: async () => new Response('<html>Login</html>', { headers: { 'Content-Type': 'text/html' } }) }), /unexpected response/);
});
test('JSON service errors retain their message', async () => {
  await assert.rejects(getJson('/api/status', { fetcher: async () => response({ error: 'Model unavailable' }, 409) }), /Model unavailable/);
});

test('upload fetches the current session token and sends the file with browser multipart headers', async () => {
  const file = new File(['Feature\n1'], 'traffic.CSV', { type: 'text/csv' });
  const calls = [];
  const result = await createScan(file, { fetcher: async (path, options) => {
    calls.push(path);
    assert.equal(options.credentials, 'same-origin');
    if (path === '/api/session') return response({ csrf_token: 'current-token' });
    assert.equal(options.method, 'POST');
    assert.equal(options.headers['X-Session-Token'], 'current-token');
    assert.equal(options.headers['Content-Type'], undefined);
    assert.equal(options.body.get('file').name, file.name);
    assert.equal(await options.body.get('file').text(), await file.text());
    return response({ summary: { id: 'scan-1' } }, 201);
  } });
  assert.deepEqual(calls, ['/api/session', '/api/scans']);
  assert.equal(result.summary.id, 'scan-1');
});

test('bad files are rejected before fetching or posting', async () => {
  let calls = 0;
  const options = { fetcher: async () => { calls++; return response({}); } };
  await assert.rejects(createScan(new File(['1'], 'traffic.txt'), options), /Choose a CSV/);
  await assert.rejects(createScan(new File([], 'empty.csv'), options), /empty/);
  assert.throws(() => validateScanFile({ name: 'large.csv', size: 10 * 1024 * 1024 + 1 }), /10 MB/);
  assert.equal(calls, 0);
});

test('expired or missing session tokens cannot start an upload', async () => {
  const file = new File(['1'], 'traffic.csv');
  for (const [body, status, expected] of [[{}, 200, 403], [{}, 401, 401]]) {
    const paths = [];
    await assert.rejects(createScan(file, { fetcher: async path => { paths.push(path); return response(body, status); } }), error => error.status === expected);
    assert.deepEqual(paths, ['/api/session']);
  }
});

test('busy and validation responses preserve status and message without retrying the upload', async () => {
  const file = new File(['1'], 'traffic.csv');
  for (const status of [400, 403, 409, 413, 429]) {
    let posts = 0;
    await assert.rejects(createScan(file, { fetcher: async path => {
      if (path === '/api/session') return response({ csrf_token: 'token' });
      posts++; return response({ error: `Upload failed ${status}` }, status);
    } }), error => error.status === status && error.message === `Upload failed ${status}`);
    assert.equal(posts, 1);
  }
});

test('result queries encode search/filter and retain server-clamped page metadata', async () => {
  const result = await getScanResults('scan-id', { page: 500, filter: 'alerts', query: 'SCAN-00001 & attack', fetcher: async path => {
    const url = new URL(path, 'http://localhost');
    assert.equal(url.searchParams.get('page'), '500');
    assert.equal(url.searchParams.get('filter'), 'alerts');
    assert.equal(url.searchParams.get('q'), 'SCAN-00001 & attack');
    return response({ page: 2, page_size: 25, total: 60, records: [] });
  } });
  assert.equal(result.page, 2);
  assert.equal(result.page_size, 25);
});
