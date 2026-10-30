export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function requestJson(path, { signal, fetcher = fetch, headers, ...request } = {}) {
  const response = await fetcher(path, { ...request, signal, credentials: 'same-origin', headers: { Accept: 'application/json', ...headers } });
  if (response.status === 401) throw new ApiError('Your session has expired. Sign in to continue.', 401);
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new ApiError('The service returned an unexpected response. Try refreshing.', response.status);
  }
  const body = await response.json();
  if (!response.ok) throw new ApiError(body.error || 'The service could not complete the request.', response.status);
  return body;
}

export function getJson(path, options) {
  return requestJson(path, options);
}

export async function getExperiments(options) {
  const data = await getJson('/api/experiments', options);
  if (data?.schema_version !== 1 || !Array.isArray(data.experiments)) {
    throw new ApiError('The experiment response is not supported. Refresh after updating the service.', 502);
  }
  return data;
}

export async function getOverview(options) {
  const status = await getJson('/api/status', options);
  if (!status.ready) return { status, summary: null };
  const summary = await getJson('/api/summary', options);
  // Never present a mixture of two training runs as one snapshot.
  if (summary.run_id !== status.run_id) throw new ApiError('The model changed while loading. Refresh to load the new run.', 409);
  return { status, summary };
}

export function validateScanFile(file, maxBytes = 10 * 1024 * 1024) {
  if (!file || !file.name?.toLowerCase().endsWith('.csv')) throw new ApiError('Choose a CSV file containing flow features.', 400);
  if (!file.size) throw new ApiError('The CSV is empty. Choose a file with at least one record.', 400);
  if (file.size > maxBytes) throw new ApiError(`Choose a CSV of ${maxBytes / (1024 * 1024)} MB or smaller.`, 400);
}

export async function createScan(file, options) {
  validateScanFile(file);
  // Fetch the current session token instead of storing one in the static build.
  const session = await getJson('/api/session', options);
  validateScanFile(file, session.scan_max_bytes || 10 * 1024 * 1024);
  if (typeof session.csrf_token !== 'string' || !session.csrf_token) throw new ApiError('Could not confirm this session. Reload the page before scanning.', 403);
  const body = new FormData();
  body.append('file', file);
  return requestJson('/api/scans', { ...options, method: 'POST', headers: { 'X-Session-Token': session.csrf_token }, body });
}

export function getScanResults(id, { page = 0, filter = 'all', query = '', ...options } = {}) {
  const params = new URLSearchParams({ page, filter, q: query });
  return getJson(`/api/scans/${encodeURIComponent(id)}?${params}`, options);
}

export async function getScanExplanation(id, row, summary, options) {
  if (!Number.isInteger(row.index) || row.index < 0) throw new ApiError('Choose a valid scan record.', 400);
  const data = await getJson(`/api/scans/${encodeURIComponent(id)}/explain/${row.index}`, options);
  if (data.scan_id !== id || data.record_index !== row.index || data.record_id !== row.id ||
      data.run_id !== summary.run_id || data.predicted_class !== row.prediction || data.model !== summary.classifier) {
    throw new ApiError('The explanation does not match this scan record and model. Reopen the scan and try again.', 409);
  }
  if (!['raw model score', 'probability'].includes(data.output_unit) || !Array.isArray(data.terms)) {
    throw new ApiError('The explanation format is not supported. Refresh after updating the service.', 502);
  }
  return data;
}
