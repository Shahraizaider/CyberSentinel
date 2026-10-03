import { test } from 'node:test';
import assert from 'node:assert/strict';
import { getJson, getOverview } from '../src/api.js';

const response = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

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
