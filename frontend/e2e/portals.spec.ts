import { createHmac } from 'node:crypto';
import { expect, test, type Page } from '@playwright/test';

const testSecret = process.env.JWT_SECRET_KEY ?? 'local-e2e-secret';
const testBaseUrl = process.env.PLAYWRIGHT_BASE_URL ?? 'http://127.0.0.1:3000';

function token(claims: Record<string, unknown>) {
  const encode = (value: unknown) => Buffer.from(JSON.stringify(value)).toString('base64url');
  const header = encode({ alg: 'HS256', typ: 'JWT' });
  const payload = encode({ sub: '100', type: 'access', exp: Math.floor(Date.now() / 1000) + 3600, ...claims });
  const signature = createHmac('sha256', testSecret).update(`${header}.${payload}`).digest('base64url');
  return `${header}.${payload}.${signature}`;
}

async function signInForTest(page: Page, claims: Record<string, unknown>) {
  await page.context().addCookies([{ name: 'dreams_access', value: token(claims), url: testBaseUrl, httpOnly: true, sameSite: 'Lax' }]);
}

async function mockApi(page: Page, handler: (path: string, method: string, body: string) => unknown) {
  const calls: { path: string; method: string; body: string }[] = [];
  await page.route('**/api/backend/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = `${url.pathname.replace('/api/backend/', '')}${url.search}`;
    const body = request.postData() ?? '';
    calls.push({ path, method: request.method(), body });
    const response = handler(path, request.method(), body);
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(response) });
  });
  return calls;
}

async function mockLogout(page: Page) {
  await page.route('**/api/auth/logout', route => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true }) }));
}

const ownerSnapshot = {
  observed_at: '2026-11-25T00:00:00Z', period: 'month', period_start: '2026-11-01', data_scope: 'test',
  inventory: { database_total: 2, database_approved: 1, available: 1, booked: 0, expiring_within_7_days: 0, demo_inventory_count: 156, demo_inventory_notice: 'Demo only' },
  sales: { realized_net_sales_inr: 0, collected_gross_inr: 0, pending_receivables_inr: 0, issued_invoice_gst_inr: 0, gst_note: 'Test', vendor_payouts_payable_inr: null, net_profit_margin_percent: null },
  runtime_sales: { realized_net_sales_inr: 0, collected_gross_inr: 0, pending_receivables_inr: 0, confirmed_or_completed_bookings: 0, active_quotation_records: 0, issued_gst_documents: 0, scope: 'test', note: 'Test snapshot', net_sales_note: null },
  pipeline: { requests_total: 0, requests_open: 0, indicative_request_value_inr: 0, notice: 'Test', },
  staff: [], area_sales: [], vendors: { registered_profiles: 0, payout_ledger_configured: false }, configuration_gaps: [],
};

test('customer dashboard tabs and estimate link open the named destinations', async ({ page }) => {
  await signInForTest(page, { portal_scope: 'CUSTOMER', role: 'customer' });
  await mockLogout(page);
  const notifications = [{ id: 8, event_type: 'campaign_update', title: 'Quote updated', body: 'Your request was reviewed.', channel: 'in_app', is_read: false, created_at: '2026-11-25T00:00:00Z' }];
  const calls = await mockApi(page, (path, method) => {
    if (path === 'campaign-orders/mine' || path === 'bookings/mine') return [];
    if (path === 'notifications/mine' && method === 'PATCH') { notifications[0].is_read = true; return { ...notifications[0] }; }
    if (path === 'notifications/mine') return { unread_count: notifications.filter(item => !item.is_read).length, items: notifications };
    if (path === 'customer/profile') return { full_name: 'Test Customer', email: 'customer@example.test', company_name: 'Test Co', phone_verified: true, gstin_on_file: false };
    if (path === 'developer/issues' && method === 'POST') return { id: 9, issue_code: 'DEV-TEST123', status: 'open', created_at: '2026-11-26T00:00:00Z' };
    return { detail: 'unexpected route' };
  });
  await page.goto('/customer-portal');
  await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible();

  for (const [button, heading] of [
    ['Enquiries & quotations', 'Enquiries & quotations'],
    ['Bookings & holds', 'Confirmed bookings and temporary holds'],
    ['Bills & payments', 'Bills & payment receipts'],
    ['Saved favourites', 'Saved placements'],
    ['Notifications & support', 'Notifications'],
  ]) {
    await page.getByRole('button', { name: button }).click();
    await expect(page.getByRole('heading', { name: heading })).toBeVisible();
  }
  await page.getByRole('button', { name: 'Mark read' }).click();
  await expect(page.getByText('0 unread')).toBeVisible();
  expect(calls.some(call => call.path === 'notifications/mine/8/read' && call.method === 'PATCH')).toBeTruthy();
  await page.getByRole('button', { name: 'Report a technical issue' }).click();
  await page.getByPlaceholder('Issue title').fill('Campaign estimate is stale');
  await page.getByPlaceholder('What happened? Add steps to reproduce if possible.').fill('The displayed total did not update after changing the campaign duration.');
  await page.getByRole('button', { name: 'Send report' }).click();
  await expect(page.getByRole('status')).toContainText('DEV-TEST123');
  expect(calls.some(call => call.path === 'developer/issues' && call.method === 'POST')).toBeTruthy();
  await page.getByRole('link', { name: /build an estimate/i }).click();
  await expect(page).toHaveURL(/\/customer-portal\/estimate-tool$/);
  await expect(page.getByRole('heading', { name: /build an estimate/i })).toBeVisible();
  await page.getByRole('link', { name: 'Back to workspace' }).click();
  await expect(page).toHaveURL(/\/customer-portal$/);
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page).toHaveURL(/\/auth\/signin\?portal=customer/);
});

test('customer estimate calculates pricing and submits a campaign request', async ({ page }) => {
  await signInForTest(page, { portal_scope: 'CUSTOMER', role: 'customer' });
  const asset = { id: 'DA-PUN-TEST', sr_no: '1', city: 'Pune', area: 'Baner', media_category: 'Outdoor Hoardings', title: 'Baner test hoarding', format_code: 'FL', format_label: 'Front-lit', is_digital: false, width_ft: 30, height_ft: 20, qty: 1, area_sqft: 600, display_cost_pm: 100000, installation_cost: 1000, printing_cost: 2000, availability: 'Immediate', is_immediate: true, remark: '', lat: 18.56, lng: 73.77, vendor_name: 'Test Media', vendor_verified: true, status: 'Approved', min_booking_days: 30, is_demo_data: false };
  const calls = await mockApi(page, (path, method, body) => {
    if (path.startsWith('inventory')) return { total: 1, items: [asset] };
    if (path === 'pricing/estimate') return { estimate: { status: 'VALID', currency: 'INR', line_items: [{ asset_id: asset.id, title: asset.title, format_code: 'FL', duration_months: 1, monthly_rate: 100000, display_subtotal: 100000, installation_charge: 1000, printing_charge: 2000, production_charge: 0, line_total: 103000 }], totals: { subtotal_display: 100000, installation_total: 1000, printing_total: 2000, production_total: 0, additional_services_total: 0, platform_commission: 8240, taxable_amount: 111240, gst_rate: 0.18, place_of_supply_state_code: '27', supply_type: 'Intra-State (CGST+SGST)', cgst_amount: 10011.6, sgst_amount: 10011.6, igst_amount: 0, gst_amount: 20023.2, grand_total: 131263.2 } } };
    if (path === 'campaign-orders' && method === 'POST') return { order: { order_id: 'ORD-E2E-001', status: 'REQUEST_RECEIVED', message: 'Campaign request saved.', start_date: '2026-12-01', end_date: '2026-12-31', items: [{ asset_id: asset.id, title: asset.title, area: asset.area, city: asset.city, format_code: 'FL', slots_requested: 1 }], total_inr: 131263.2, created_at: null }, pricing: { grand_total: 131263.2 }, replayed: false };
    if (path === 'campaign-orders/mine' || path === 'bookings/mine') return [];
    if (path === 'customer/profile') return { full_name: 'Test Customer', email: 'customer@example.com', company_name: 'Test Co', phone_verified: true, gstin_on_file: false };
    if (path === 'notifications/mine') return { unread_count: 0, items: [] };
    return { detail: `unexpected ${method} ${path} ${body}` };
  });
  await page.goto('/customer-portal/estimate-tool?asset_id=DA-PUN-TEST');
  await expect(page.getByRole('heading', { name: 'Build an estimate' })).toBeVisible();
  await page.getByRole('button', { name: 'Calculate estimate' }).click();
  await expect(page.getByText('₹1,31,263')).toBeVisible();
  await page.getByLabel('Campaign starts').fill('2026-12-01');
  await page.getByLabel('Campaign ends').fill('2026-12-31');
  await page.getByRole('button', { name: 'Submit request & open workspace' }).click();
  await expect(page).toHaveURL(/\/customer-portal\?view=requests&order_id=ORD-E2E-001/);
  expect(calls.some(call => call.path === 'pricing/estimate' && call.method === 'POST')).toBeTruthy();
  expect(calls.some(call => call.path === 'campaign-orders' && call.method === 'POST')).toBeTruthy();
});

test('vendor property and availability actions call their matching APIs', async ({ page }) => {
  await signInForTest(page, { portal_scope: 'VENDOR', role: 'vendor', kyc_status: 'APPROVED' });
  await mockLogout(page);
  let assets = [{ id: 22, asset_code: 'DA-PUN-V022', title: 'FC Road hoarding', format_type: 'FL', width_ft: 40, height_ft: 20, verification_status: 'Approved', monthly_rate_inr: 185000, availability: [] }];
  const calls = await mockApi(page, (path, method) => {
    if (path === 'vendor/dashboard') return { profile: { business_name: 'Test Media', verification_status: 'Approved Partner', headquarters_city: 'Pune', gstin_on_file: true, pan_on_file: true, license_on_file: true }, inventory: { total: assets.length, approved: 1, pending_review: 0, occupied: 0, expiring_within_7_days: 0 }, finance: { collected_gross_inr: 0, pending_payout_inr: null, completed_payout_inr: null }, bookings: [], payout_ledger_configured: false };
    if (path === 'vendor/assets' && method === 'GET') return assets;
    if (path === 'vendor/map') return { scope: 'vendor', observed_at: '2026-11-25T00:00:00Z', counts: { available: 0, sold: 0, on_hold: 0, pending_approval: 0 }, points: [] };
    if (path === 'vendor/orders' || path === 'vendor/enquiries') return [];
    if (path === 'vendor/assets' && method === 'POST') { assets = [...assets, { ...assets[0], id: 23, asset_code: 'DA-PUN-V023', title: 'Baner test listing', verification_status: 'Pending Verification' }]; return { id: 23, asset_code: 'DA-PUN-V023', title: 'Baner test listing', verification_status: 'Pending Verification', message: 'Submitted' }; }
    if (path === 'vendor/assets/22/availability' && method === 'POST') return { id: 9, asset_id: 22, from: '2026-12-01', to: '2026-12-31', status: 'Blocked' };
    return { detail: `unexpected ${method} ${path}` };
  });
  await page.goto('/vendor-portal');
  await expect(page.getByRole('heading', { name: 'Vendor workspace' })).toBeVisible();
  await page.getByLabel('Detailed location title *').fill('Baner high street facing Wakad');
  await page.getByLabel('Pune corridor *').fill('Baner');
  await page.getByLabel('Width (ft) *').fill('40');
  await page.getByLabel('Height (ft) *').fill('20');
  await page.getByLabel('Monthly media rate (₹) *').fill('185000');
  await page.getByLabel('Latitude *').fill('18.5635');
  await page.getByLabel('Longitude *').fill('73.7768');
  await page.getByRole('button', { name: /submit asset for admin verification/i }).click();
  await expect(page.getByText(/DA-PUN-V023 submitted/)).toBeVisible();
  expect(calls.some((call) => call.path === 'vendor/assets' && call.method === 'POST')).toBeTruthy();

  await page.getByText('Manage availability calendar').first().click();
  await page.locator('input[name="from"]').first().fill('2026-12-01');
  await page.locator('input[name="to"]').first().fill('2026-12-31');
  await page.locator('select[name="status"]').first().selectOption({ label: 'Blocked' });
  await page.getByRole('button', { name: 'Save window' }).first().click();
  await expect(page.getByRole('status')).toContainText('Availability window');
  expect(calls.some((call) => call.path === 'vendor/assets/22/availability' && call.method === 'POST')).toBeTruthy();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page).toHaveURL(/\/auth\/signin\?portal=vendor/);
});

test('staff dashboard refreshes queues without rendering a dead same-page action', async ({ page }) => {
  await signInForTest(page, { portal_scope: 'STAFF', role: 'sales_manager', permissions: ['manage:enquiries'] });
  await mockLogout(page);
  let requests = 0;
  await mockApi(page, (path) => {
    if (path === 'staff/workspace') { requests += 1; return { user: { id: 100, name: 'Test Staff', email: 'staff@example.test', role: 'sales_manager', roles: ['sales_manager'] }, permissions: ['manage:enquiries'], queues: [{ key: 'enquiries', label: 'Campaign request review', count: 1, scope: 'Shared team queue' }], finance_access: false, note: 'Test data' }; }
    if (path === 'campaign-orders' || path === 'notifications/mine') return path === 'notifications/mine' ? { unread_count: 0, items: [] } : [];
    return { detail: 'unexpected route' };
  });
  await page.goto('/staff-portal');
  await expect(page.getByRole('heading', { name: 'Staff workbench' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Campaign request review' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Current access' })).toHaveCount(0);
  await page.locator('header').getByRole('button', { name: 'Refresh' }).click();
  await expect.poll(() => requests).toBeGreaterThan(1);
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible();
});

test('owner sections, approval action, period refresh, and CSV export work', async ({ page }) => {
  await signInForTest(page, { portal_scope: 'ADMIN', role: 'owner', permissions: ['owner:revenue_all'] });
  await mockLogout(page);
  const pending = [{ id: 22, asset_code: 'DA-PUN-V022', title: 'FC Road hoarding', area: 'FC Road', format_type: 'FL', category: 'Outdoor Hoardings', width_ft: 40, height_ft: 20, monthly_rate_inr: 185000, latitude: 18.56, longitude: 73.77, vendor_name: 'Test Media', status: 'Pending Verification', created_at: '2026-11-25T00:00:00Z' }];
  const pendingVendors = [{ user_id: 903, business_name: 'Pune Media Partner', permit: 'PMC-2026-903', status: 'Pending Verification', created_at: '2026-11-25T00:00:00Z' }];
  const calls = await mockApi(page, (path, method) => {
    if (path === 'notifications/mine') return { unread_count: 0, items: [] };
    if (path.startsWith('owner/dashboard')) return ownerSnapshot;
    if (path === 'owner/vendors/pending') return pendingVendors;
    if (path === 'owner/vendors/903/decision' && method === 'PATCH') return { user_id: 903, status: 'Approved' };
    if (path === 'owner/media-assets/pending') return pending;
    if (path === 'owner/media-assets/22/decision' && method === 'PATCH') return { id: 22, asset_code: 'DA-PUN-V022', verification_status: 'Approved' };
    return { detail: `unexpected ${method} ${path}` };
  });
  await page.goto('/owner-admin-portal');
  await expect(page.getByRole('heading', { name: 'Business overview' })).toBeVisible();
  await page.getByLabel('Sales period').selectOption('quarter');
  await expect.poll(() => calls.some((call) => call.path.includes('period=quarter'))).toBeTruthy();
  const downloadReady = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export CSV' }).click();
  expect((await downloadReady).suggestedFilename()).toMatch(/dreams-area-sales-quarter\.csv/);
  await page.getByRole('button', { name: 'Asset review' }).click();
  await expect(page.getByRole('heading', { name: 'Submitted media assets' })).toBeVisible();
  await page.getByRole('button', { name: 'Approve listing' }).click();
  await expect(page.getByRole('status')).toContainText('Approved');
  expect(calls.some((call) => call.path === 'owner/media-assets/22/decision' && call.method === 'PATCH')).toBeTruthy();
  await page.getByRole('button', { name: 'Vendor review' }).click();
  await expect(page.getByRole('heading', { name: 'Vendor applications' })).toBeVisible();
  await page.getByRole('button', { name: 'Approve vendor' }).click();
  await expect(page.getByRole('status')).toContainText('Pune Media Partner: Approved');
  expect(calls.some((call) => call.path === 'owner/vendors/903/decision' && call.method === 'PATCH')).toBeTruthy();
  await page.getByRole('button', { name: 'Admin modules' }).click();
  await expect(page.getByRole('heading', { name: 'Admin modules' })).toBeVisible();
  const monitoringLink = page.getByRole('link', { name: 'System health' });
  await expect(monitoringLink).toHaveAttribute('href', '/owner-admin-portal/monitoring');
  await page.goto('/owner-admin-portal/monitoring');
  await expect(page.getByRole('heading', { name: 'Application monitoring' })).toBeVisible();
  const dashboardLink = page.getByRole('link', { name: 'Back to owner dashboard' });
  await expect(dashboardLink).toHaveAttribute('href', '/owner-admin-portal');
  await page.goto('/owner-admin-portal');
  await expect(page.getByRole('heading', { name: 'Business overview' })).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page).toHaveURL(/\/auth\/signin\?portal=admin/);
});
