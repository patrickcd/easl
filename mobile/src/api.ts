import { client } from '@/client/client.gen';

client.setConfig({
  baseUrl: '',
  credentials: 'include',
});

client.interceptors.response.use((response) => {
  if (response.status === 401) {
    const next = encodeURIComponent(window.location.pathname);
    window.location.href = `/login/?next=${next}`;
  }
  return response;
});

export { client };
