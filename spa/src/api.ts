import { client } from '~/client/client.gen'
import { checkServerBuildId } from '~/version'

client.setConfig({
  baseUrl: '',
  credentials: 'include',
})

// hey-api throws the parsed response body on HTTP errors (with throwOnError)
// without the status code; attach it so callers can tell a confirmed 404
// (record gone) from a 500 or a lost connection.
client.interceptors.error.use((error, response) => {
  if (error && typeof error === 'object' && response)
    (error as Record<string, unknown>).status = response.status
  return error
})

client.interceptors.response.use((response) => {
  if (response.status === 401) {
    const next = encodeURIComponent(window.location.pathname)
    window.location.href = `/login/?next=${next}`
  }
  // SPA upgrade trigger (issue #15): the backend stamps its build id on
  // every API response; a mismatch with ours flags the app as outdated.
  checkServerBuildId(response.headers.get('x-app-version'))
  return response
})

export { client }
