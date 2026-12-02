import { createHmac } from 'node:crypto';
import { expect, test } from '@playwright/test';

const testSecret = process.env.JWT_SECRET_KEY ?? 'local-e2e-secret';

function accessToken() {
  const encode = (value: unknown) => Buffer.from(JSON.stringify(value)).toString('base64url');
  const header = encode({ alg: 'HS256', typ: 'JWT' });
  const payload = encode({ sub: '42', type: 'access', exp: Math.floor(Date.now() / 1000) + 3600, role: 'customer', portal_scope: 'CUSTOMER' });
  const signature = createHmac('sha256', testSecret).update(`${header}.${payload}`).digest('base64url');
  return `${header}.${payload}.${signature}`;
}

test('homepage lets visitors reach the marketplace and view inventory state', async ({ page }) => {
  const inventoryQueries: URL[] = [];
  await page.route('**/api/backend/inventory**', (route) => {
    inventoryQueries.push(new URL(route.request().url()));
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ total: 0, items: [] }),
    });
  });

  await page.goto('/');
  await expect(page.getByRole('heading', { name: /make your brand unmissable/i })).toBeVisible();
  await page.getByRole('link', { name: /explore the marketplace/i }).click();
  await expect(page.getByRole('heading', { name: 'Find the right place to be seen.' })).toBeVisible();
  await expect(page.getByText('0 placements found')).toBeVisible();
  await page.getByLabel('Minimum monthly media rate').fill('50000');
  await expect.poll(() => inventoryQueries.some(url => url.searchParams.get('min_price') === '50000')).toBeTruthy();
});

test('customer signup normalizes a local Indian mobile number and shows the local OTP', async ({ page }) => {
  let signupPayload: Record<string, string> | undefined;
  await page.route('**/api/auth/signup', async (route) => {
    signupPayload = route.request().postDataJSON() as Record<string, string>;
    await route.fulfill({
      status: 202,
      contentType: 'application/json',
      body: JSON.stringify({ user_id: '42', portal: 'customer', verification_required: true, debug_code: '123456' }),
    });
  });

  await page.goto('/auth/signup/customer');
  await page.getByLabel('Full name').fill('Test Customer');
  await page.getByLabel('Company or organization').fill('Pune Test Company');
  await page.getByLabel('Work email').fill('customer@example.com');
  await page.getByLabel('Mobile number').fill('98765 43210');
  await page.locator('#password').fill('LocalTestPassword#123');
  await page.getByLabel('Confirm password').fill('LocalTestPassword#123');
  await page.getByRole('button', { name: 'Create account' }).click();

  await expect(page).toHaveURL(/\/auth\/verify-otp\?/);
  await expect(page.getByText('Development code:')).toContainText('123456');
  expect(signupPayload?.phone).toBe('+919876543210');
});

test('customer sign-in sends the selected portal and opens the customer workspace', async ({ page }) => {
  let loginPayload: Record<string, string> | undefined;
  await page.route('**/api/auth/signin', async route => {
    loginPayload = route.request().postDataJSON() as Record<string, string>;
    await route.fulfill({
      status: 200,
      headers: { 'Set-Cookie': `dreams_access=${accessToken()}; Path=/; HttpOnly; SameSite=Lax` },
      contentType: 'application/json',
      body: JSON.stringify({ portal: 'customer', role: 'customer' }),
    });
  });
  await page.route('**/api/backend/**', async route => {
    const url = new URL(route.request().url());
    const path = url.pathname.replace('/api/backend/', '');
    const payload = path === 'customer/profile'
      ? { full_name: 'Signed In Customer', email: 'customer@example.com', company_name: 'Test Co', phone_verified: true, gstin_on_file: false }
      : path === 'notifications/mine' ? { unread_count: 0, items: [] } : [];
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(payload) });
  });

  await page.goto('/auth/signin?portal=customer');
  await page.getByLabel('Work email').fill('customer@example.com');
  await page.getByRole('textbox', { name: 'Password' }).fill('LocalTestPassword#123');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page).toHaveURL(/\/customer-portal$/);
  await expect(page.getByRole('heading', { name: 'Welcome back, Signed' })).toBeVisible();
  expect(loginPayload?.portal).toBe('customer');
  expect(loginPayload?.email).toBe('customer@example.com');
});

test('QR scan checks the placement and links to a prefilled customer estimate', async ({ page }) => {
  await page.route('**/api/backend/qr/DA-PUN-QR01', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ id: 'DA-PUN-QR01', title: 'Baner QR placement', area: 'Baner', city: 'Pune', width_ft: 40, height_ft: 20, display_cost_pm: 100000, booking_status: 'Available', available_from: '2026-12-01', can_request_booking: true, booking_note: 'Dates require owner confirmation.', is_demo_data: false }),
  }));

  await page.goto('/scan/DA-PUN-QR01');
  await expect(page.getByRole('heading', { name: 'Check this banner' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Baner QR placement' })).toBeVisible();
  const requestLink = page.locator('a[href^="/auth/signin?portal=customer"]');
  await expect(requestLink).toHaveAttribute('href', /from=.*customer-portal/);
  await requestLink.click();
  await expect(page).toHaveURL(/\/auth\/signin\?portal=customer&from=/);
});
