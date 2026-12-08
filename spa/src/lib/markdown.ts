import DOMPurify from 'dompurify'
import { marked } from 'marked'

/**
 * Render untrusted markdown (case note content) to sanitized HTML — the
 * client-side equivalent of the Django page's cmarkgfm rendering. DOMPurify
 * strips scripts, event handlers and other dangerous markup.
 */
export function renderMarkdown(source: string): string {
  const html = marked.parse(source, { async: false })
  return DOMPurify.sanitize(html)
}
