import { expect, test } from '@playwright/test';

test('auth proxy accepts same-origin browser metadata without an Origin header', async ({ request }) => {
  const response = await request.post('/api/auth/signup', {
    data: {},
    headers: { 'Sec-Fetch-Site': 'same-origin' },
  });

  // The body is intentionally invalid for signup; 422 confirms the request
  // passed the origin guard and reached backend validation.
  expect(response.status()).toBe(422);
});

test('auth proxy accepts a matching local HTTP Origin for the production build', async ({ request, baseURL }) => {
  const response = await request.post('/api/auth/signup', {
    data: {},
    headers: { Origin: baseURL!, 'Sec-Fetch-Site': 'same-origin' },
  });

  expect(response.status()).toBe(422);
});

test('auth proxy rejects explicitly cross-site requests', async ({ request }) => {
  const response = await request.post('/api/auth/signup', {
    data: {},
    headers: {
      Origin: 'https://attacker.example',
      'Sec-Fetch-Site': 'cross-site',
    },
  });

  expect(response.status()).toBe(403);
});

test('auth proxy recognizes the public origin behind a trusted reverse proxy', async ({ request }) => {
  const response = await request.post('/api/auth/signup', {
    data: {},
    headers: {
      Origin: 'https://market.example',
      'X-Forwarded-Host': 'market.example',
      'X-Forwarded-Proto': 'https',
      'Sec-Fetch-Site': 'same-origin',
    },
  });

  expect(response.status()).toBe(422);
});
