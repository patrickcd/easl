/**
 * Human-readable message for a hey-api error value (returned by SDK calls
 * or thrown when called with `throwOnError`). Django Ninja errors carry a
 * `detail` that is either a string (HttpError) or an array of validation
 * issues.
 */
export function extractErrorMessage(err: unknown): string {
  if (typeof err === 'object' && err !== null && 'detail' in err) {
    const detail = (err as { detail: unknown }).detail
    if (typeof detail === 'string')
      return detail
    if (Array.isArray(detail)) {
      return detail
        .map(item =>
          typeof item === 'object' && item !== null && 'msg' in item
            ? String((item as { msg: unknown }).msg)
            : String(item),
        )
        .join('; ')
    }
  }
  if (err instanceof Error && err.message)
    return err.message
  return 'Something went wrong. Please try again.'
}
