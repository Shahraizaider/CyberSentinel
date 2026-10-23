export function contribution(value, unit, signed = true) {
  if (!Number.isFinite(value)) return '—';
  const prefix = signed && value > 0 ? '+' : '';
  return unit === 'probability' ? `${prefix}${(value * 100).toFixed(2)} pp` : `${prefix}${value.toFixed(3)}`;
}

export function rawValue(value) {
  if (value == null) return 'Missing (imputed)';
  return Number.isFinite(value) ? value.toLocaleString('en-US', { maximumSignificantDigits: 6 }) : 'Unavailable';
}

export function modelOutput(value, unit) {
  if (!Number.isFinite(value)) return '—';
  return unit === 'probability' ? `${(value * 100).toFixed(2)}%` : value.toFixed(3);
}
