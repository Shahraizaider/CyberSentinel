export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export async function getJson(path, { signal, fetcher = fetch } = {}) {
  const response = await fetcher(path, { signal, credentials: 'same-origin', headers: { Accept: 'application/json' } });
  if (response.status === 401) throw new ApiError('Your session has expired. Sign in to continue.', 401);
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new ApiError('The service returned an unexpected response. Try refreshing.', response.status);
  }
  const body = await response.json();
  if (!response.ok) throw new ApiError(body.error || 'The service could not complete the request.', response.status);
  return body;
}

export async function getOverview(options) {
  const status = await getJson('/api/status', options);
  if (!status.ready) return { status, summary: null };
  const summary = await getJson('/api/summary', options);
  // Never present a mixture of two training runs as one snapshot.
  if (summary.run_id !== status.run_id) throw new ApiError('The model changed while loading. Refresh to load the new run.', 409);
  return { status, summary };
}
