import type { MediaAsset } from '../types/marketplace';

const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? '/api/backend').replace(/\/$/, '');

export interface InventoryFilters {
  area?: string;
  format_code?: string;
  min_price?: number;
  max_price?: number;
  immediate_only?: boolean;
  start_date?: string;
  end_date?: string;
  limit?: number;
  offset?: number;
}

export interface InventoryResponse {
  total: number;
  items: MediaAsset[];
}

export interface CampaignOrderRequest {
  items: { asset_id: string; slots_requested?: number }[];
  start_date: string;
  end_date: string;
  idempotency_key: string;
}

export interface CampaignOrderResponse {
  order: {
    order_id: string;
    status: 'REQUEST_RECEIVED' | string;
    message: string;
    start_date: string;
    end_date: string;
    items: { asset_id: string; title: string; area: string; city: string; format_code: string; slots_requested: number }[];
    total_inr: number;
    created_at: string | null;
  };
  pricing: { grand_total: number; currency?: string; [key: string]: unknown };
  replayed: boolean;
}

export interface PricingResponse {
  currency: 'INR' | string;
  line_items: Array<{
    asset_id: string;
    title: string;
    format_code: string;
    duration_months: number;
    monthly_rate: number;
    display_subtotal: number;
    installation_charge: number;
    printing_charge: number;
    production_charge: number;
    line_total: number;
  }>;
  subtotal_display: number;
  installation_total: number;
  printing_total: number;
  production_total: number;
  additional_services_total: number;
  platform_commission: number;
  taxable_amount: number;
  gst_rate: number;
  place_of_supply_state_code: string;
  supply_type: string;
  cgst_amount: number;
  sgst_amount: number;
  igst_amount: number;
  gst_amount: number;
  grand_total: number;
}

export interface OwnerMonitoringSnapshot {
  observed_at: string;
  application: { name: string; version: string; status: 'healthy' | 'degraded'; uptime_seconds: number; started_at: string };
  checks: {
    liveness: { status: string };
    readiness: { status: string };
    database: { status: string; latency_ms: number };
  };
  http_metrics: {
    scope: 'process_local' | string;
    aggregated_across_workers: boolean;
    resets_on_process_restart: boolean;
    requests_total: number;
    requests_4xx: number;
    requests_5xx: number;
    average_latency_ms: number | null;
    approximate_p95_latency_ms: number | null;
    requests_by_method_status: { method: string; status: number; count: number }[];
  };
}

export interface OwnerDashboardSnapshot {
  observed_at: string;
  period: string;
  period_start: string | null;
  data_scope: string;
  inventory: { database_total: number; database_approved: number; available: number; booked: number; expiring_within_7_days: number; demo_inventory_count: number; demo_inventory_notice: string };
  sales: { realized_net_sales_inr: number; collected_gross_inr: number; pending_receivables_inr: number; issued_invoice_gst_inr: number; gst_note: string; vendor_payouts_payable_inr: number | null; net_profit_margin_percent: number | null };
  runtime_sales: { realized_net_sales_inr: number | null; collected_gross_inr: number; pending_receivables_inr: number; confirmed_or_completed_bookings: number; active_quotation_records: number; issued_gst_documents: number; scope: string; note: string; net_sales_note: string | null };
  pipeline: { requests_total: number; requests_open: number; indicative_request_value_inr: number; verified_checkout_count: number; verified_checkout_gross_inr: number; notice: string };
  staff: { user_id: number; name: string; email: string; roles: string[]; realized_net_sales_inr: number; collected_gross_inr: number; attributed_bookings: number; monthly_target_inr: number | null; commission_inr: number | null; base_salary_inr: number | null; finance_configuration: string }[];
  area_sales: { area: string; realized_net_sales_inr: number; collected_gross_inr: number; bookings: number }[];
  vendors: { registered_profiles: number; payout_ledger_configured: boolean };
  configuration_gaps: string[];
}

export interface PendingMediaAsset {
  id: number; asset_code: string; title: string; area: string; format_type: string; category: string;
  width_ft: number; height_ft: number; monthly_rate_inr: number | null; latitude: number; longitude: number;
  vendor_name: string; status: string; created_at: string;
}

export interface PendingVendorApplication {
  user_id: number; business_name: string; permit: string | null; status: string; created_at: string;
}

export interface StaffWorkspaceSnapshot {
  user: { id: number; name: string; email: string; role: string; roles: string[] };
  permissions: string[];
  queues: { key: string; label: string; count: number; scope: string }[];
  finance_access: boolean;
  note: string;
}

export interface VendorDashboardSnapshot {
  profile: null | { business_name: string; verification_status: string; headquarters_city: string; gstin_on_file: boolean; pan_on_file: boolean; license_on_file: boolean };
  public_demo_vendor?: null | { name: string; public_demo_listings: number; is_demo_data: boolean; notice: string };
  inventory: { total: number; approved: number; pending_review: number; occupied: number; expiring_within_7_days: number; available_now?: number; sold_out_now?: number; on_hold_now?: number; live_assets?: number; demo_assets?: number; upcoming_bookings?: number; expired_permits?: number };
  finance: { collected_gross_inr: number; pending_payout_inr: number | null; completed_payout_inr: number | null };
  bookings: { booking_code: string; asset_id: number; asset_code?: string | null; asset_title?: string; start_date: string; end_date: string; status: string; hold_expires_at?: string | null; total_payable_inr: number; customer_name?: string; customer_email?: string | null; execution_status: string; proof_count: number }[];
  payout_ledger_configured: boolean;
  finance_notice?: string;
}

export interface VendorMediaAsset {
  id: number;
  asset_code: string;
  title: string;
  format_type: string;
  width_ft: number;
  height_ft: number;
  verification_status: string;
  monthly_rate_inr: number | null;
  availability: { id: number; from: string; to: string | null; status: string }[];
  installation_charge_inr?: number;
  printing_charge_inr?: number;
  area?: string;
  latitude?: number;
  longitude?: number;
  images?: { url: string; caption: string | null; primary: boolean }[];
}

export interface VendorMapSnapshot {
  scope: string;
  observed_at: string;
  counts: Record<string, number>;
  points: { asset_id: number; asset_code: string; title: string; area: string; latitude: number; longitude: number; verification_status: string; state: 'AVAILABLE' | 'SOLD' | 'ON_HOLD' | 'PENDING_APPROVAL' | 'CHECK_DATES'; current_booking: null | { booking_code: string; start_date: string; end_date: string; status: string; customer_name: string; customer_email: string | null }; hold_expires_at: string | null; next_booking_start: string | null; available_from: string | null }[];
}

export interface VendorCampaignOrder {
  order_id: string; status: string; start_date: string; end_date: string; payment_status: string;
  customer: { name: string; email: string } | null;
  items: { asset_id: string; title: string; area: string; city: string; format_code: string; slots_requested: number; image_url?: string | null }[];
  campaign_estimate_inr: number; estimate_scope: string; created_at: string | null;
}

export interface VendorEnquiry {
  id: number; enquiry_code: string; asset_code: string | null; contact_name: string; contact_email: string;
  contact_phone: string; company_name: string | null; message: string | null; status: string;
  start_date: string | null; end_date: string | null; estimate_total_inr: number | null; created_at: string;
}

export interface CustomerOrder {
  order_id: string;
  status: string;
  message: string;
  start_date: string;
  end_date: string;
  items: { asset_id: string; title: string; area: string; city: string; format_code: string; slots_requested: number }[];
  pricing: { grand_total?: number; taxable_amount?: number; gst_amount?: number; [key: string]: unknown };
  total_inr: number;
  final_total_inr?: number | null;
  payment_method?: 'CASH' | 'BANK_TRANSFER' | 'RAZORPAY' | null;
  payment_status?: 'NOT_STARTED' | 'PENDING_REVIEW' | 'VERIFIED' | 'REJECTED';
  payment_reference?: string | null;
  payment_review_note?: string | null;
  payment_submitted_at?: string | null;
  payment_verified_at?: string | null;
  hold_status?: 'NOT_RESERVED' | 'ACTIVE' | 'EXPIRED' | 'CONFIRMED';
  hold_expires_at?: string | null;
  booking_codes?: string[];
  place_of_supply_state_code?: string | null;
  supply_type?: string;
  invoices?: InvoiceSummary[];
  refunds?: RefundSummary[];
  created_at: string | null;
  customer?: { name: string; email: string } | null;
}

export interface InvoiceSummary {
  invoice_id: number; invoice_number: string; financial_year: string | null; issued_at: string | null;
  campaign_order_id: string | null; booking_code: string | null; placement: string | null; asset_code: string | null;
  period: { start: string; end: string } | null; sac_code: string; taxable_amount_inr: number; cgst_amount_inr: number;
  sgst_amount_inr: number; igst_amount_inr: number; total_amount_inr: number; place_of_supply_state_code: string | null;
  supply_type: string; customer_gstin: string | null; supplier_gstin: string | null; payment_status: string;
}

export interface InvoiceDetail extends InvoiceSummary {
  document_type: string;
  place_of_supply?: string | null;
  supplier: { legal_name: string; gstin: string | null; address: string; state_code: string; state?: string | null };
  recipient: { name: string; contact: string; email: string; gstin: string | null; billing_address: string | null; state?: string | null };
  description: string; reverse_charge: boolean; notes: string | null;
}

export interface RefundSummary {
  refund_id: number; campaign_order_id: string | null; payment_id: number; booking_id: number; amount_inr: number;
  reason: string; status: 'Refund Pending' | 'Processed' | 'Failed'; credit_note_number: string | null;
  provider_reference: string | null; requested_at: string | null; processed_at: string | null;
}

export interface PaymentConfig {
  online_payments_enabled: boolean; razorpay_key_id: string | null; currency: string; mode: string;
  offline_methods: string[]; hold_minutes_for_online_payment: number;
}

export interface RazorpayOrder {
  order_id: string; razorpay_order_id: string; amount_paise: number; currency: string; key_id: string; merchant_name: string;
  prefill: { name: string; email: string; contact: string }; hold_status?: string; hold_expires_at?: string | null;
}

export interface PendingProof {
  proof_id: number; booking_code: string; asset_code: string; placement: string; vendor: string; execution_status: string;
  campaign_period: { start: string; end: string }; photo_url: string | null; gps: { lat: number | null; lng: number | null }; captured_at: string;
}

export interface BookingReviewRecord {
  id: string; review_id: number; customer_name: string; asset_code: string | null; asset_title: string; area: string;
  rating: number; visibility_rating: number; mounting_quality_rating: number; title: string; comment: string;
  verified_completed_order: boolean; vendor_reply: string | null; vendor_replied_at: string | null; created_at: string | null;
  status?: 'Published' | 'Hidden'; moderation_note?: string | null;
}

export interface CustomerBooking {
  booking_id: string;
  asset_id: string;
  asset_title?: string;
  status: string;
  start_date: string;
  end_date: string;
  hold_expires_at?: string | null;
  total_payable: number;
  taxable_amount?: number;
  gst_amount?: number;
  grand_total?: number;
}

export interface AccountNotifications {
  unread_count: number;
  items: { id: number; event_type: string; title: string; body: string; channel: string; is_read: boolean; created_at: string | null }[];
}

export interface CustomerProfile {
  full_name: string;
  email: string;
  company_name: string;
  phone_verified: boolean;
  gstin_on_file: boolean;
}

async function getDashboardData<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/${path}`, { headers: { Accept: 'application/json' }, credentials: 'include', cache: 'no-store', signal });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError('Dashboard data is temporarily unavailable. Check the API connection.');
  }
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload && typeof payload === 'object' && 'detail' in payload ? String((payload as { detail: unknown }).detail) : `Dashboard request failed (HTTP ${response.status}).`;
    throw new ApiError(detail, response.status);
  }
  if (!payload || typeof payload !== 'object') throw new ApiError('Dashboard returned an unexpected response.');
  return payload as T;
}

export const getOwnerDashboard = (period = 'month', signal?: AbortSignal) => getDashboardData<OwnerDashboardSnapshot>(`owner/dashboard?period=${encodeURIComponent(period)}`, signal);
export const getPendingVendors = (signal?: AbortSignal) => getDashboardData<PendingVendorApplication[]>('owner/vendors/pending', signal);
export const decideVendor = (userId: number, decision: 'Approved' | 'Rejected' | 'Under Review') => patchDashboardData<{ user_id: number; status: string }>(`owner/vendors/${userId}/decision`, { decision });
export const getPendingMediaAssets = (signal?: AbortSignal) => getDashboardData<PendingMediaAsset[]>('owner/media-assets/pending', signal);
export const getStaffWorkspace = (signal?: AbortSignal) => getDashboardData<StaffWorkspaceSnapshot>('staff/workspace', signal);
export const getVendorDashboard = (signal?: AbortSignal) => getDashboardData<VendorDashboardSnapshot>('vendor/dashboard', signal);
export const getVendorAssets = (signal?: AbortSignal) => getDashboardData<VendorMediaAsset[]>('vendor/assets', signal);
export const getVendorMap = (signal?: AbortSignal) => getDashboardData<VendorMapSnapshot>('vendor/map', signal);
export const getVendorOrders = (signal?: AbortSignal) => getDashboardData<VendorCampaignOrder[]>('vendor/orders', signal);
export const getVendorEnquiries = (signal?: AbortSignal) => getDashboardData<VendorEnquiry[]>('vendor/enquiries', signal);
export const getCustomerOrders = (signal?: AbortSignal) => getDashboardData<CustomerOrder[]>('campaign-orders/mine', signal);
export const getCustomerBookings = (signal?: AbortSignal) => getDashboardData<CustomerBooking[]>('bookings/mine', signal);
export const getCustomerProfile = (signal?: AbortSignal) => getDashboardData<CustomerProfile>('customer/profile', signal);
export const getMyNotifications = (signal?: AbortSignal) => getDashboardData<AccountNotifications>('notifications/mine', signal);
export const markNotificationRead = (id: number) => patchDashboardData<AccountNotifications['items'][number]>(`notifications/mine/${id}/read`, {});
export const submitCustomerCheckout = (orderId: string, payment_method: 'CASH' | 'BANK_TRANSFER', payment_reference?: string) => postDashboardData<CustomerOrder>(`campaign-orders/${encodeURIComponent(orderId)}/checkout`, { payment_method, payment_reference });
export const reserveCustomerHold = (orderId: string) => postDashboardData<CustomerOrder>(`campaign-orders/${encodeURIComponent(orderId)}/hold`, {});
export const getCampaignPaymentReview = (signal?: AbortSignal) => getDashboardData<CustomerOrder[]>('campaign-orders/payment-review', signal);
export const getCampaignOrders = (signal?: AbortSignal) => getDashboardData<CustomerOrder[]>('campaign-orders', signal);
export const reviewCampaignPayment = (orderId: string, decision: 'VERIFIED' | 'REJECTED', note?: string) => patchDashboardData<CustomerOrder>(`campaign-orders/${encodeURIComponent(orderId)}/payment-review`, { decision, note });
export const getCustomerInvoices = (signal?: AbortSignal) => getDashboardData<InvoiceSummary[]>('customer/invoices', signal);
export const getCustomerInvoice = (invoiceId: number, signal?: AbortSignal) => getDashboardData<InvoiceDetail>(`customer/invoices/${invoiceId}`, signal);
export const getPaymentConfig = (signal?: AbortSignal) => getDashboardData<PaymentConfig>('payments/config', signal);
export const createRazorpayOrder = (orderId: string) => postDashboardData<RazorpayOrder>('payments/razorpay/orders', { order_id: orderId });
export const verifyRazorpayPayment = (body: { order_id: string; razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string }) => postDashboardData<CustomerOrder & { outcome: string; invoices: InvoiceSummary[] }>('payments/razorpay/verify', body);
export const getRefunds = (status?: RefundSummary['status'], signal?: AbortSignal) => getDashboardData<RefundSummary[]>(`payments/refunds${status ? `?status=${encodeURIComponent(status)}` : ''}`, signal);
export const requestRefund = (body: { order_id: string; amount_inr: number; reason: string; cancel_bookings?: boolean | null }) => postDashboardData<{ order_id: string; provider: string; refunds: RefundSummary[] }>('payments/refunds', body);
export const decideRefund = (refundId: number, status: 'Processed' | 'Failed', provider_reference?: string) => patchDashboardData<RefundSummary>(`payments/refunds/${refundId}`, { status, provider_reference });
export const gstRegisterUrl = (fromDate: string, toDate: string) => `${API_BASE}/owner/gst-register.csv?from_date=${encodeURIComponent(fromDate)}&to_date=${encodeURIComponent(toDate)}`;
export const getPendingProofs = (signal?: AbortSignal) => getDashboardData<PendingProof[]>('owner/proofs', signal);
export const decideProof = (proofId: number, decision: 'APPROVED' | 'REJECTED', note = '') => patchDashboardData<{ proof_id: number; booking_code: string; decision: string; execution_status: string }>(`owner/proofs/${proofId}/decision`, { decision, note });
export const getModerationReviews = (signal?: AbortSignal) => getDashboardData<BookingReviewRecord[]>('owner/reviews', signal);
export const moderateReview = (reviewId: number, status: 'Published' | 'Hidden', note = '') => patchDashboardData<BookingReviewRecord>(`owner/reviews/${reviewId}`, { status, note });
export const getVendorReviews = (signal?: AbortSignal) => getDashboardData<BookingReviewRecord[]>('vendor/reviews', signal);
export const replyToReview = (reviewId: number, reply: string) => patchDashboardData<BookingReviewRecord>(`vendor/reviews/${reviewId}/reply`, { reply });
export const submitBookingReview = (bookingCode: string, body: { rating: number; visibility_rating: number; mounting_quality_rating: number; title: string; comment: string }) => postDashboardData<BookingReviewRecord>(`bookings/${encodeURIComponent(bookingCode)}/review`, body);
export const sendCampaignQuote = (orderId: string, final_total_inr: number) => patchDashboardData<CustomerOrder>(`campaign-orders/${encodeURIComponent(orderId)}/status`, { status: 'QUOTATION_SENT', final_total_inr });

async function postDashboardData<T>(path: string, body: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/${path}`, {
      method: 'POST', headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      credentials: 'include', cache: 'no-store', body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError('The service is unavailable. Check the API connection.');
  }
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload && typeof payload === 'object' && 'detail' in payload ? String((payload as { detail: unknown }).detail) : `Request failed (HTTP ${response.status}).`;
    throw new ApiError(detail, response.status);
  }
  return payload as T;
}

export const createVendorAsset = (body: { title: string; area: string; format_type: 'FL' | 'NL' | 'BL' | 'LED'; width_ft: number; height_ft: number; monthly_rate_inr: number; latitude: number; longitude: number; remark?: string }) => postDashboardData<{ id: number; asset_code: string; title: string; verification_status: string; message: string }>('vendor/assets', body);
export const addVendorAvailability = (assetId: number, body: { available_from: string; available_to?: string; status: 'Available' | 'Blocked' }) => postDashboardData<{ id: number; asset_id: number; from: string; to: string | null; status: string }>(`vendor/assets/${assetId}/availability`, body);
export async function uploadVendorAssetPhoto(assetId: number, file: File, caption = '') {
  const presign = await postDashboardData<{ presigned_url: string | null; object_key: string; content_type?: string }>('uploads/presign', {
    filename: file.name, size_bytes: file.size, content_type: file.type, purpose: 'vendor_asset_photo',
  });
  if (!presign.presigned_url) throw new ApiError('Private photo storage is not configured. Ask operations to enable S3 uploads.');
  let response: Response;
  try { response = await fetch(presign.presigned_url, { method: 'PUT', headers: { 'Content-Type': presign.content_type ?? file.type }, body: file }); }
  catch { throw new ApiError('The media photo could not be uploaded to private storage.'); }
  if (!response.ok) throw new ApiError(`Photo upload failed (HTTP ${response.status}).`);
  return postDashboardData<{ id: number; asset_id: number; url: string | null; caption: string; primary: boolean }>(`vendor/assets/${assetId}/images`, { object_key: presign.object_key, caption, primary: true });
}
export const decideMediaAsset = (assetId: number, decision: 'Approved' | 'Rejected' | 'Under Review', reason = '') => patchDashboardData<{ id: number; asset_code: string; verification_status: string }>(`owner/media-assets/${assetId}/decision`, { decision, reason });

export async function uploadVendorProof(bookingCode: string, file: File, gpsLat?: number, gpsLng?: number) {
  const presign = await postDashboardData<{ presigned_url: string | null; object_key: string; method?: string; content_type?: string }>('uploads/presign', {
    filename: file.name, size_bytes: file.size, content_type: file.type, purpose: 'proof_of_display',
  });
  if (!presign.presigned_url) throw new ApiError('Proof storage is not configured. Ask operations to enable uploads.');
  let uploadResponse: Response;
  try { uploadResponse = await fetch(presign.presigned_url, { method: 'PUT', headers: { 'Content-Type': presign.content_type ?? file.type }, body: file }); }
  catch { throw new ApiError('The proof file could not be uploaded to storage.'); }
  if (!uploadResponse.ok) throw new ApiError(`Proof upload failed (HTTP ${uploadResponse.status}).`);
  return postDashboardData<{ proof_id: number; booking_code: string; execution_status: string; admin_approved: boolean; message: string }>(`vendor/bookings/${encodeURIComponent(bookingCode)}/proof`, {
    object_key: presign.object_key, gps_lat: gpsLat, gps_lng: gpsLng,
  });
}

async function patchDashboardData<T>(path: string, body: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/${path}`, { method: 'PATCH', headers: { Accept: 'application/json', 'Content-Type': 'application/json' }, credentials: 'include', cache: 'no-store', body: JSON.stringify(body) });
  } catch { throw new ApiError('The service is unavailable. Check the API connection.'); }
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload && typeof payload === 'object' && 'detail' in payload ? String((payload as { detail: unknown }).detail) : `Request failed (HTTP ${response.status}).`;
    throw new ApiError(detail, response.status);
  }
  return payload as T;
}

export async function getOwnerMonitoring(signal?: AbortSignal): Promise<OwnerMonitoringSnapshot> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/owner/monitoring`, { headers: { Accept: 'application/json' }, credentials: 'include', cache: 'no-store', signal });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError('Monitoring service is unavailable. Check the backend connection.');
  }
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload && typeof payload === 'object' && 'detail' in payload
      ? String((payload as { detail: unknown }).detail)
      : `Could not load monitoring status (HTTP ${response.status}).`;
    throw new ApiError(detail, response.status);
  }
  if (!payload || typeof payload !== 'object' || !('application' in payload) || !('http_metrics' in payload)) {
    throw new ApiError('The monitoring service returned an unexpected response.');
  }
  return payload as OwnerMonitoringSnapshot;
}

export async function calculatePricing(
  items: { asset_id: string; duration_months: number; slots_requested?: number }[],
  signal?: AbortSignal,
): Promise<PricingResponse> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/pricing/estimate`, {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      credentials: 'include',
      cache: 'no-store',
      signal,
      body: JSON.stringify({ items }),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError('The estimate service is temporarily unavailable. Please try again shortly.');
  }
  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload && typeof payload === 'object' && 'detail' in payload
      ? String((payload as { detail: unknown }).detail)
      : `Could not calculate estimate (HTTP ${response.status}).`;
    throw new ApiError(detail, response.status);
  }
  if (!payload || typeof payload !== 'object' || !('estimate' in payload)) {
    throw new ApiError('The pricing service returned an unexpected response.');
  }
  const estimate = (payload as { estimate?: { status?: string; currency?: string; line_items?: Array<Record<string, unknown>>; totals?: Record<string, unknown> } }).estimate;
  if (!estimate || estimate.status === 'INVALID' || !Array.isArray(estimate.line_items) || !estimate.totals) {
    throw new ApiError('The pricing service returned an incomplete estimate.');
  }
  const total = (key: string) => {
    const value = Number(estimate.totals?.[key]);
    return Number.isFinite(value) ? value : 0;
  };
  return {
    currency: estimate.currency ?? 'INR',
    line_items: estimate.line_items.map((line) => ({
      asset_id: typeof line.asset_id === 'string' ? line.asset_id : `${line.format_code}-${line.title}`,
      title: String(line.title ?? 'Campaign service'),
      format_code: String(line.format_code ?? 'SERVICE'),
      duration_months: Number(line.duration_months ?? 1),
      monthly_rate: Number(line.monthly_rate ?? 0),
      display_subtotal: Number(line.display_subtotal ?? 0),
      installation_charge: Number(line.installation_charge ?? 0),
      printing_charge: Number(line.printing_charge ?? 0),
      production_charge: Number(line.production_charge ?? 0),
      line_total: Number(line.line_total ?? 0),
    })),
    subtotal_display: total('subtotal_display'),
    installation_total: total('installation_total'),
    printing_total: total('printing_total'),
    production_total: total('production_total'),
    additional_services_total: total('additional_services_total'),
    platform_commission: total('platform_commission'),
    taxable_amount: total('taxable_amount'),
    gst_rate: total('gst_rate'),
    place_of_supply_state_code: String(estimate.totals?.place_of_supply_state_code ?? '27'),
    supply_type: String(estimate.totals?.supply_type ?? 'Intra-State (CGST+SGST)'),
    cgst_amount: total('cgst_amount'),
    sgst_amount: total('sgst_amount'),
    igst_amount: total('igst_amount'),
    gst_amount: total('gst_amount'),
    grand_total: total('grand_total'),
  };
}

export class ApiError extends Error {
  constructor(message: string, public readonly status?: number) {
    super(message);
    this.name = 'ApiError';
  }
}

export async function createCampaignOrder(
  request: CampaignOrderRequest,
  signal?: AbortSignal,
): Promise<CampaignOrderResponse> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/campaign-orders`, {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      credentials: 'include',
      cache: 'no-store',
      signal,
      body: JSON.stringify(request),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError('The campaign request service is temporarily unavailable. Please try again shortly.');
  }

  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload && typeof payload === 'object' && 'detail' in payload
      ? String((payload as { detail: unknown }).detail)
      : `Could not submit the campaign request (HTTP ${response.status}).`;
    throw new ApiError(detail, response.status);
  }
  if (!payload || typeof payload !== 'object' || !('order' in payload) || !('pricing' in payload)) {
    throw new ApiError('The campaign request service returned an unexpected response.');
  }
  const result = payload as CampaignOrderResponse;
  if (!result.order || typeof result.order.order_id !== 'string' || typeof result.order.status !== 'string'
    || !result.pricing || typeof result.pricing.grand_total !== 'number') {
    throw new ApiError('The campaign request service returned incomplete order details.');
  }
  return result;
}

export function isMediaAsset(value: unknown): value is MediaAsset {
  if (!value || typeof value !== 'object') return false;
  const asset = value as Partial<MediaAsset>;
  const stringFields: (keyof MediaAsset)[] = [
    'id', 'sr_no', 'city', 'area', 'media_category', 'title', 'format_label',
    'availability', 'remark', 'vendor_name', 'status',
  ];
  const numberFields: (keyof MediaAsset)[] = [
    'width_ft', 'height_ft', 'qty', 'area_sqft', 'display_cost_pm',
    'installation_cost', 'printing_cost', 'lat', 'lng', 'min_booking_days',
  ];
  return stringFields.every((field) => typeof asset[field] === 'string')
    && numberFields.every((field) => typeof asset[field] === 'number' && Number.isFinite(asset[field]))
    && ['FL', 'NL', 'BL', 'LED'].includes(String(asset.format_code))
    && typeof asset.is_digital === 'boolean'
    && typeof asset.is_immediate === 'boolean'
    && typeof asset.vendor_verified === 'boolean'
    && typeof asset.is_demo_data === 'boolean';
}

export async function getInventory(
  filters: InventoryFilters = {},
  signal?: AbortSignal,
): Promise<InventoryResponse> {
  const query = new URLSearchParams();
  if (filters.area?.trim()) query.set('area', filters.area.trim());
  if (filters.format_code) query.set('format_code', filters.format_code);
  if (filters.min_price !== undefined && filters.min_price > 0) query.set('min_price', String(filters.min_price));
  if (filters.max_price && filters.max_price > 0) query.set('max_price', String(filters.max_price));
  if (filters.immediate_only) query.set('immediate_only', 'true');
  if (filters.start_date && filters.end_date) {
    query.set('start_date', filters.start_date);
    query.set('end_date', filters.end_date);
  }
  if (filters.limit) query.set('limit', String(filters.limit));
  if (filters.offset !== undefined) query.set('offset', String(filters.offset));

  const queryString = query.toString();
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/inventory${queryString ? `?${queryString}` : ''}`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      cache: 'no-store',
      credentials: 'include',
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError('Marketplace inventory is temporarily unavailable. Please try again shortly.');
  }

  if (!response.ok) throw new ApiError(`Could not load inventory (HTTP ${response.status}).`, response.status);
  const payload: unknown = await response.json();
  if (!payload || typeof payload !== 'object' || !Array.isArray((payload as InventoryResponse).items)) {
    throw new ApiError('The marketplace returned an unexpected inventory response.');
  }
  const pagePayload = payload as InventoryResponse & { limit?: number; offset?: number };
  const items = pagePayload.items;
  if (!items.every(isMediaAsset)) throw new ApiError('The marketplace returned an invalid inventory item.');

  const reportedTotal = Number(pagePayload.total);
  const total = Number.isSafeInteger(reportedTotal) && reportedTotal >= 0 ? reportedTotal : items.length;
  const hasServerPagination = Number.isSafeInteger(pagePayload.limit) && Number.isSafeInteger(pagePayload.offset);
  const pageItems = !hasServerPagination && filters.limit
    ? items.slice(filters.offset ?? 0, (filters.offset ?? 0) + filters.limit)
    : items;

  return { total, items: pageItems };
}
