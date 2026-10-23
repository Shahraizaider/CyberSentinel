import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createScan, getExperiments, getJson, getOverview, getScanResults, validateScanFile } from '../src/api.js';

const response = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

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
