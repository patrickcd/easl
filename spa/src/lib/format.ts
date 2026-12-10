/**
 * Format a number for display with fixed decimal places and thousands
 * separators, e.g. 1234.5 → "1,234.50". Missing values render as "—"
 * rather than an empty string so card layouts keep their height.
 */
export function formatNumber(value: number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || Number.isNaN(value))
    return '—'
  return value.toLocaleString('en-GB', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
}
