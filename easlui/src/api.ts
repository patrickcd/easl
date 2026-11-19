import { client } from '@/client/client.gen';

client.setConfig({
  baseUrl: '',
  credentials: 'include',
});

export { client };
