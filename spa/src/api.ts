import { client } from '~/client/client.gen'
import { checkServerBuildId } from '~/version'

client.setConfig({
  baseUrl: '',
  credentials: 'include',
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
