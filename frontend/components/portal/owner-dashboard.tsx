'use client';

import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { Activity, ArrowDownRight, ArrowLeft, ArrowUpRight, BadgeCheck, Building2, CircleAlert, Clock3, QrCode, RefreshCw, Users } from 'lucide-react';
import { ApiError, decideMediaAsset, decideVendor, getOwnerDashboard, getPendingMediaAssets, getPendingVendors, type OwnerDashboardSnapshot, type PendingMediaAsset, type PendingVendorApplication } from '../../lib/api-client';
import { legacyDemoStaff } from '../../data/legacy-demo-staff';
import { NotificationInbox } from './notification-inbox';
import { formatServerDate, formatServerDateTime } from '../../lib/server-time';

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });
type View = 'overview' | 'staff' | 'vendors' | 'assets' | 'banners' | 'enquiries' | 'orders' | 'modules';
type SalesBanner = { id: number; title: string; location: string; image_url: string; target_url: string | null; placement: string; status: string; starts_at: string | null; ends_at: string | null };

const adminModules = [
  ['Owner command center', 'Connected', 'Live sales, verified collections and area rollups'],
  ['Staff roles & permissions', 'Connected', 'RBAC roles and registered staff accounts'],
  ['LED slots & calendar', 'Partial', 'Capacity checks exist; persistent schedule needs setup'],
  ['Message delivery logs', 'Partial', 'Provider configuration required'],
  ['Vendor management', 'Connected', 'Profiles and verification status'],
  ['Vendor verification', 'Connected', 'Review vendor applications'],
  ['Media inventory review', 'Connected', 'Approve submitted media assets'],
  ['Location management', 'Partial', 'Corridors are created from verified vendor submissions'],
  ['Service catalogue', 'Setup required', 'No service catalogue records configured'],
  ['Media pricing rules', 'Partial', 'Vendor media rates; full policy configuration required'],
  ['Enquiry queue', 'Connected', 'Persisted campaign requests'],
  ['Quotation management', 'Partial', 'Estimate requests exist; formal quote issuance is not connected'],
  ['Campaign management', 'Partial', 'Campaign request pipeline; operational booking persistence needed'],
  ['Booking management', 'Partial', 'Current hold service is process-local'],
  ['Payment management', 'Partial', 'Verified provider ledger is not connected to requests'],
  ['GST invoices', 'Partial', 'Invoice records and credit-note adjustments need configuration'],
  ['Portfolio & case studies', 'Setup required', 'No approved content records configured'],
  ['Testimonials', 'Setup required', 'No verified testimonials configured'],
  ['Content management', 'Setup required', 'CMS integration not configured'],
  ['Notifications', 'Partial', 'Delivery provider required'],
  ['Staff workspace', 'Connected', 'Staff access and role-aware views'],
  ['Reports, settings & audit', 'Partial', 'Basic reports available; full settings and audit console needed'],
] as const;

function Metric({ label, value, note, icon: Icon }: { label: string; value: string; note: string; icon: typeof Activity }) {
  return <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="flex items-start justify-between gap-3"><p className="text-sm font-semibold text-slate-500">{label}</p><Icon size={18} className="text-amber-700" /></div><p className="mt-4 text-2xl font-extrabold tracking-tight text-slate-950">{value}</p><p className="mt-2 text-xs leading-5 text-slate-500">{note}</p></article>;
}

export function OwnerDashboard() {
  const [data, setData] = useState<OwnerDashboardSnapshot | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [view, setView] = useState<View>('overview');
  const [period, setPeriod] = useState('month');
  const [pendingAssets, setPendingAssets] = useState<PendingMediaAsset[]>([]);
  const [pendingVendors, setPendingVendors] = useState<PendingVendorApplication[]>([]);
  const [assetsLoading, setAssetsLoading] = useState(false);
  const [vendorsLoading, setVendorsLoading] = useState(false);
  const [assetError, setAssetError] = useState('');
  const [assetNotice, setAssetNotice] = useState('');
  const [vendorError, setVendorError] = useState('');
  const [vendorNotice, setVendorNotice] = useState('');
  const [vendorBusy, setVendorBusy] = useState<number | null>(null);
  const [salesBanners, setSalesBanners] = useState<SalesBanner[]>([]);
  const [bannersError, setBannersError] = useState('');
  const [enquiries, setEnquiries] = useState<Array<Record<string, any>>>([]);
  const [enquiriesError, setEnquiriesError] = useState('');
  const [enquiryNotice, setEnquiryNotice] = useState('');
  const [manualEnquiry, setManualEnquiry] = useState({ contact_name: '', contact_email: '', contact_phone: '', company_name: '', asset_code: '', message: '' });
  const [orders, setOrders] = useState<Array<Record<string, any>>>([]);
  const [ordersError, setOrdersError] = useState('');

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setError('');
    try { setData(await getOwnerDashboard(period, signal)); }
    catch (reason) {
      if (reason instanceof DOMException && reason.name === 'AbortError') return;
      setError(reason instanceof ApiError && reason.status === 403 ? 'Owner dashboard access is required.' : reason instanceof Error ? reason.message : 'Dashboard data could not be loaded.');
    } finally { if (!signal?.aborted) setLoading(false); }
  }, [period]);

  useEffect(() => { const controller = new AbortController(); void refresh(controller.signal); return () => controller.abort(); }, [refresh]);

  useEffect(() => {
    if (view !== 'assets') return;
    const controller = new AbortController();
    setAssetsLoading(true); setAssetError('');
    getPendingMediaAssets(controller.signal).then((rows) => { if (!controller.signal.aborted) setPendingAssets(rows); })
      .catch((reason: unknown) => { if (!controller.signal.aborted) setAssetError(reason instanceof Error ? reason.message : 'Review queue could not be loaded.'); })
      .finally(() => { if (!controller.signal.aborted) setAssetsLoading(false); });
    return () => controller.abort();
  }, [view]);

  useEffect(() => {
    if (view !== 'vendors') return;
    const controller = new AbortController();
    setVendorsLoading(true); setVendorError('');
    getPendingVendors(controller.signal).then((rows) => { if (!controller.signal.aborted) setPendingVendors(rows); })
      .catch((reason: unknown) => { if (!controller.signal.aborted) setVendorError(reason instanceof Error ? reason.message : 'Vendor review queue could not be loaded.'); })
      .finally(() => { if (!controller.signal.aborted) setVendorsLoading(false); });
    return () => controller.abort();
  }, [view]);

  useEffect(() => {
    if (view !== 'orders') return;
    const controller = new AbortController();
    fetch('/api/backend/campaign-orders', { credentials: 'include', cache: 'no-store', signal: controller.signal })
      .then(async response => { const payload = await response.json(); if (!response.ok) throw new Error(payload?.detail || 'Booking requests could not be loaded.'); return payload as Array<Record<string, any>>; })
      .then(setOrders).catch(reason => { if (!controller.signal.aborted) setOrdersError(reason instanceof Error ? reason.message : 'Booking requests could not be loaded.'); });
    return () => controller.abort();
  }, [view]);

  useEffect(() => {
    if (view !== 'enquiries') return;
    const controller = new AbortController();
    fetch('/api/backend/owner/enquiries', { credentials: 'include', cache: 'no-store', signal: controller.signal })
      .then(async response => { const payload = await response.json(); if (!response.ok) throw new Error(payload?.detail || 'Enquiries could not be loaded.'); return payload as Array<Record<string, any>>; })
      .then(setEnquiries).catch(reason => { if (!controller.signal.aborted) setEnquiriesError(reason instanceof Error ? reason.message : 'Enquiries could not be loaded.'); });
    return () => controller.abort();
  }, [view]);

  useEffect(() => {
    if (view !== 'banners') return;
    const controller = new AbortController();
    setBannersError('');
    fetch('/api/backend/owner/sales-banners', { credentials: 'include', cache: 'no-store', signal: controller.signal })
      .then(async response => { const payload = await response.json(); if (!response.ok) throw new Error(payload?.detail || 'Sales banners could not be loaded.'); return payload as SalesBanner[]; })
      .then(setSalesBanners).catch(reason => { if (!controller.signal.aborted) setBannersError(reason instanceof Error ? reason.message : 'Sales banners could not be loaded.'); });
    return () => controller.abort();
  }, [view]);

  function exportAreaCsv() {
    if (!data) return;
    const rows = [['Area', 'Bookings', 'Realized net sales INR', 'Collected gross INR'], ...data.area_sales.map((row) => [row.area, row.bookings, row.realized_net_sales_inr, row.collected_gross_inr])];
    const csv = rows.map((row) => row.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const anchor = document.createElement('a'); anchor.href = url; anchor.download = `dreams-area-sales-${period}.csv`; anchor.click(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function reviewAsset(asset: PendingMediaAsset, decision: 'Approved' | 'Rejected' | 'Under Review') {
    setAssetError(''); setAssetNotice('');
    try {
      const result = await decideMediaAsset(asset.id, decision);
      setAssetNotice(`${result.asset_code}: ${result.verification_status}.`);
      setPendingAssets((current) => current.filter((row) => row.id !== asset.id));
      void refresh();
    } catch (reason) { setAssetError(reason instanceof Error ? reason.message : 'Review action failed.'); }
  }

  async function reviewVendor(vendor: PendingVendorApplication, decision: 'Approved' | 'Rejected' | 'Under Review') {
    setVendorError(''); setVendorNotice(''); setVendorBusy(vendor.user_id);
    try {
      const result = await decideVendor(vendor.user_id, decision);
      setVendorNotice(`${vendor.business_name}: ${result.status}.`);
      if (decision === 'Under Review') setPendingVendors(current => current.map(row => row.user_id === vendor.user_id ? { ...row, status: result.status } : row));
      else setPendingVendors(current => current.filter(row => row.user_id !== vendor.user_id));
      void refresh();
    } catch (reason) { setVendorError(reason instanceof Error ? reason.message : 'Vendor review action failed.'); }
    finally { setVendorBusy(null); }
  }

  async function signOut() {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' }).catch(() => undefined);
    window.location.assign('/auth/signin?portal=admin');
  }

  async function submitManualEnquiry(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setEnquiriesError(''); setEnquiryNotice('');
    try {
      const response = await fetch('/api/backend/enquiries/manual', {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(manualEnquiry),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result?.detail || 'The enquiry could not be saved.');
      setEnquiries(current => [result, ...current]);
      setManualEnquiry({ contact_name: '', contact_email: '', contact_phone: '', company_name: '', asset_code: '', message: '' });
      setEnquiryNotice(`${result.enquiry_code} saved and attributed to your staff account.`);
    } catch (reason) { setEnquiriesError(reason instanceof Error ? reason.message : 'The enquiry could not be saved.'); }
  }

  return <main className="min-h-screen bg-slate-100 px-4 py-7 text-slate-900 sm:px-8">
    <div className="mx-auto max-w-7xl">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div><Link href="/" className="inline-flex items-center gap-2 text-sm font-semibold text-slate-500 hover:text-slate-900"><ArrowLeft size={16} />DreamsAdverstings</Link><p className="mt-5 text-xs font-bold uppercase tracking-[.18em] text-amber-700">Owner command center</p><h1 className="mt-2 text-3xl font-extrabold tracking-tight sm:text-4xl">Business overview</h1><p className="mt-2 max-w-2xl text-sm text-slate-500">Bookings, collections and inventory from persisted records. Demo marketplace fixtures are kept separate from live sales.</p></div>
        <div className="flex flex-wrap items-center gap-2"><label htmlFor="dashboard-period" className="sr-only">Sales period</label><select id="dashboard-period" value={period} onChange={(event) => setPeriod(event.target.value)} className="rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm font-semibold"><option value="week">This week</option><option value="month">This month</option><option value="quarter">This quarter</option><option value="year">This year</option><option value="all">All time</option></select><Link href="/#qr-book" className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm font-bold hover:bg-slate-50"><QrCode size={15} />QR booking</Link><Link href="/staff-portal" className="rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-bold hover:bg-slate-50">Staff workbench</Link><DeveloperAccessLink /><Link href="/owner-admin-portal/monitoring" className="rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-bold hover:bg-slate-50">System health</Link><button type="button" onClick={exportAreaCsv} disabled={!data} className="rounded-xl bg-slate-950 px-4 py-2.5 text-sm font-bold text-white disabled:opacity-50">Export CSV</button><button type="button" onClick={() => void refresh()} disabled={loading} className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-bold hover:bg-slate-50 disabled:opacity-60"><RefreshCw size={16} className={loading ? 'animate-spin' : ''} />Refresh</button><button type="button" onClick={() => void signOut()} className="rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-bold hover:bg-slate-50">Sign out</button></div>
      </header>

      <nav className="mt-7 flex gap-2 border-b border-slate-200" aria-label="Owner dashboard sections">
        {(['overview', 'staff', 'vendors', 'assets', 'enquiries', 'orders', 'banners', 'modules'] as const).map((item) => <button key={item} type="button" onClick={() => setView(item)} aria-current={view === item ? 'page' : undefined} className={`border-b-2 px-4 py-3 text-sm font-bold capitalize ${view === item ? 'border-amber-700 text-slate-950' : 'border-transparent text-slate-500 hover:text-slate-900'}`}>{item === 'staff' ? 'Staff & roles' : item === 'vendors' ? 'Vendor review' : item === 'assets' ? 'Asset review' : item === 'banners' ? 'Sales banners' : item === 'enquiries' ? 'New enquiries' : item === 'orders' ? 'Booking requests' : item === 'modules' ? 'Admin modules' : item}</button>)}
      </nav>

      <NotificationInbox />

      {data && view === 'vendors' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div><p className="text-xs font-bold uppercase tracking-wide text-amber-700">Compliance review</p><h2 className="mt-1 text-lg font-extrabold">Vendor applications</h2><p className="mt-1 text-sm text-slate-500">Approve verified media partners before they can access vendor tools.</p></div>{vendorNotice ? <p role="status" className="mt-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900">{vendorNotice}</p> : null}{vendorError ? <p role="alert" className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{vendorError}</p> : null}{vendorsLoading ? <p role="status" className="mt-4 text-sm text-slate-500">Loading vendor applications…</p> : pendingVendors.length ? <div className="mt-4 grid gap-3">{pendingVendors.map(vendor => <article key={vendor.user_id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-4"><div><h3 className="font-bold">{vendor.business_name}</h3><p className="mt-1 text-xs text-slate-500">Vendor account #{vendor.user_id} · Permit {vendor.permit || 'not supplied'} · {vendor.status}</p><p className="mt-1 text-xs text-slate-400">Submitted {formatServerDate(vendor.created_at)}</p></div><div className="flex flex-wrap gap-2"><button type="button" disabled={vendorBusy === vendor.user_id} onClick={() => void reviewVendor(vendor, 'Under Review')} className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-bold disabled:opacity-50">Review</button><button type="button" disabled={vendorBusy === vendor.user_id} onClick={() => void reviewVendor(vendor, 'Rejected')} className="rounded-lg border border-rose-200 px-3 py-2 text-xs font-bold text-rose-800 disabled:opacity-50">Reject</button><button type="button" disabled={vendorBusy === vendor.user_id} onClick={() => void reviewVendor(vendor, 'Approved')} className="rounded-lg bg-emerald-700 px-3 py-2 text-xs font-bold text-white disabled:opacity-50">{vendorBusy === vendor.user_id ? 'Saving…' : 'Approve vendor'}</button></div></article>)}</div> : !vendorError ? <p className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No pending vendor applications.</p> : null}</section> : null}

      {error ? <div role="alert" className="mt-6 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div> : null}
      {!data && loading ? <div role="status" className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 text-sm text-slate-500">Loading business records…</div> : null}
      {data && view === 'overview' ? <>
        <section className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Business KPIs">
          <Metric label="Realized sales, ex GST" value={inr.format(data.sales.realized_net_sales_inr)} note="Collected and linked to confirmed, in-execution or completed bookings." icon={ArrowUpRight} />
          <Metric label="Customer collections" value={inr.format(data.sales.collected_gross_inr)} note="Verified payments, less completed refunds." icon={Activity} />
          <Metric label="Receivables" value={inr.format(data.sales.pending_receivables_inr)} note="Remaining balance on realized bookings." icon={ArrowDownRight} />
          <Metric label="GST on invoices" value={inr.format(data.sales.issued_invoice_gst_inr)} note="Issued invoice tax total; credit-note adjustments are not modeled." icon={CircleAlert} />
          <Metric label="Approved live inventory" value={data.inventory.database_approved.toLocaleString('en-IN')} note={`${data.inventory.available} available · ${data.inventory.booked} booked · ${data.inventory.expiring_within_7_days} expiring in 7 days`} icon={Building2} />
          <Metric label="Campaign requests" value={data.pipeline.requests_open.toLocaleString('en-IN')} note={`${inr.format(data.pipeline.indicative_request_value_inr)} indicative request value; not booked sales.`} icon={Clock3} />
          <Metric label="Verified checkout payments" value={inr.format(data.pipeline.verified_checkout_gross_inr)} note={`${data.pipeline.verified_checkout_count} payment${data.pipeline.verified_checkout_count === 1 ? '' : 's'} verified by finance; awaiting booking/invoice ledger link.`} icon={BadgeCheck} />
          <Metric label="Registered vendors" value={data.vendors.registered_profiles.toLocaleString('en-IN')} note="Persisted vendor profiles in the database." icon={Users} />
          <Metric label="Demo inventory" value={data.inventory.demo_inventory_count.toLocaleString('en-IN')} note="Marketplace sample listings; excluded from live revenue and availability." icon={CircleAlert} />
        </section>

        <section className="mt-5 rounded-2xl border border-indigo-200 bg-indigo-50 p-5 sm:p-6" aria-labelledby="runtime-sales-title">
          <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-wide text-indigo-700">Live service snapshot</p><h2 id="runtime-sales-title" className="mt-1 font-extrabold text-indigo-950">Current process transactions</h2><p className="mt-1 text-sm text-indigo-900/80">These figures read the booking, payment and GST services used by the current API process.</p></div><span className="rounded-full bg-white px-3 py-1.5 text-xs font-bold text-indigo-800">Temporary · not durable</span></div>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4"><div className="rounded-xl bg-white p-4"><p className="text-xs font-semibold text-slate-500">Realized sales, ex GST</p><p className="mt-1 text-lg font-extrabold">{data.runtime_sales.realized_net_sales_inr == null ? 'Unavailable' : inr.format(data.runtime_sales.realized_net_sales_inr)}</p></div><div className="rounded-xl bg-white p-4"><p className="text-xs font-semibold text-slate-500">Verified collections</p><p className="mt-1 text-lg font-extrabold">{inr.format(data.runtime_sales.collected_gross_inr)}</p></div><div className="rounded-xl bg-white p-4"><p className="text-xs font-semibold text-slate-500">Open receivables</p><p className="mt-1 text-lg font-extrabold">{inr.format(data.runtime_sales.pending_receivables_inr)}</p></div><div className="rounded-xl bg-white p-4"><p className="text-xs font-semibold text-slate-500">Bookings · quotes · invoices</p><p className="mt-1 text-lg font-extrabold">{data.runtime_sales.confirmed_or_completed_bookings} · {data.runtime_sales.active_quotation_records} · {data.runtime_sales.issued_gst_documents}</p></div></div>
          <p className="mt-3 text-xs leading-5 text-indigo-900">{data.runtime_sales.note}{data.runtime_sales.net_sales_note ? ` ${data.runtime_sales.net_sales_note}` : ''}</p>
        </section>

        <section className="mt-5 grid gap-5 lg:grid-cols-[1.1fr_.9fr]">
          <article className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="font-extrabold">Sales by Pune locality</h2><p className="mt-1 text-sm text-slate-500">Only paid amounts attached to realized bookings appear here.</p>
            {data.area_sales.length ? <div className="mt-4 overflow-x-auto"><table className="w-full min-w-[520px] text-left text-sm"><thead className="text-xs uppercase tracking-wide text-slate-400"><tr><th className="py-2">Area</th><th className="py-2 text-right">Bookings</th><th className="py-2 text-right">Net sales</th><th className="py-2 text-right">Collected</th></tr></thead><tbody className="divide-y divide-slate-100">{data.area_sales.map((row) => <tr key={row.area}><td className="py-3 font-semibold">{row.area}</td><td className="py-3 text-right tabular-nums">{row.bookings}</td><td className="py-3 text-right tabular-nums">{inr.format(row.realized_net_sales_inr)}</td><td className="py-3 text-right tabular-nums">{inr.format(row.collected_gross_inr)}</td></tr>)}</tbody></table></div> : <p className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No paid booking records are linked to localities yet. Campaign requests are shown separately from sales.</p>}
          </article>
          <article className="rounded-2xl border border-amber-200 bg-amber-50 p-5 sm:p-6"><h2 className="font-extrabold text-amber-950">Data setup still needed</h2><p className="mt-1 text-sm text-amber-900/80">The dashboard leaves values blank when the underlying ledger is not implemented or configured.</p><ul className="mt-4 space-y-2 text-sm text-amber-950">{data.configuration_gaps.map((gap) => <li key={gap} className="flex gap-2"><span aria-hidden="true">•</span>{gap}</li>)}</ul><p className="mt-4 border-t border-amber-200 pt-3 text-xs leading-5 text-amber-900">{data.pipeline.notice} {data.sales.gst_note}</p></article>
        </section>
      </> : null}

      {data && view === 'staff' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="font-extrabold">Staff sales & finance</h2><p className="mt-1 text-sm text-slate-500">Sales are attributed through the quotation preparer and counted only after verified collection.</p></div><span className="rounded-full bg-slate-100 px-3 py-1.5 text-xs font-bold text-slate-600">{data.staff.length} active staff accounts</span><Link href="/developer-portal?tab=roles" className="rounded-xl bg-slate-950 px-4 py-2.5 text-xs font-bold text-white">Manage staff access &amp; roles</Link></div>
        {data.staff.length ? <div className="mt-4 overflow-x-auto"><table className="w-full min-w-[920px] text-left text-sm"><thead className="text-xs uppercase tracking-wide text-slate-400"><tr><th className="py-3">Staff member</th><th className="py-3">Role</th><th className="py-3">Attributed bookings</th><th className="py-3 text-right">Net sales</th><th className="py-3 text-right">Collected</th><th className="py-3">Target</th><th className="py-3">Commission</th><th className="py-3">Payroll</th></tr></thead><tbody className="divide-y divide-slate-100">{data.staff.map((staff) => <tr key={staff.user_id}><td className="py-3"><p className="font-bold">{staff.name}</p><p className="text-xs text-slate-500">{staff.email}</p></td><td className="py-3">{staff.roles.join(', ') || 'Unassigned'}</td><td className="py-3">{staff.attributed_bookings}</td><td className="py-3 text-right tabular-nums">{inr.format(staff.realized_net_sales_inr)}</td><td className="py-3 text-right tabular-nums">{inr.format(staff.collected_gross_inr)}</td><td className="py-3 text-slate-500">Not configured</td><td className="py-3 text-slate-500">Not configured</td><td className="py-3 text-slate-500">Not configured</td></tr>)}</tbody></table></div> : <><p className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No active staff accounts are registered in the database. The directory below is kept as an unverified example from the previous website, not as payroll or sales attribution.</p><div className="mt-4 overflow-x-auto"><table className="w-full min-w-[540px] text-left text-sm"><thead className="text-xs uppercase tracking-wide text-slate-400"><tr><th className="py-2">Legacy example name</th><th className="py-2">Role</th><th className="py-2">Department</th><th className="py-2">Finance record</th></tr></thead><tbody className="divide-y divide-slate-100">{legacyDemoStaff.map((staff) => <tr key={staff.name}><td className="py-3 font-semibold">{staff.name}</td><td className="py-3">{staff.role}</td><td className="py-3">{staff.department}</td><td className="py-3 text-slate-500">Not supplied</td></tr>)}</tbody></table></div></>}
        <p className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs leading-5 text-slate-600">{data.staff[0]?.finance_configuration ?? 'Targets, salaries, incentive tiers and expense reimbursements need approved company records before financial calculations can be shown.'} Unpaid and cancelled bookings are excluded.</p>
      </section> : null}
      {data && view === 'assets' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-wide text-indigo-700">Vendor verification gate</p><h2 className="mt-1 text-lg font-extrabold">Submitted media assets</h2><p className="mt-1 text-sm text-slate-500">Only non-demo vendor submissions appear here. Approved listings become eligible for public discovery.</p></div><button onClick={() => setView('modules')} className="rounded-lg border border-slate-300 px-3 py-2 text-xs font-bold">Module status</button></div>{assetNotice ? <p role="status" className="mt-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900">{assetNotice}</p> : null}{assetError ? <p role="alert" className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{assetError}</p> : null}{assetsLoading ? <p role="status" className="mt-4 text-sm text-slate-500">Loading review queue…</p> : pendingAssets.length ? <div className="mt-4 grid gap-3">{pendingAssets.map((asset) => <article key={asset.id} className="rounded-xl border border-slate-200 p-4"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="font-extrabold">{asset.title}</p><p className="mt-1 text-xs text-slate-500">{asset.asset_code} · {asset.vendor_name} · {asset.area}</p><p className="mt-1 text-xs text-slate-500">{asset.format_type} · {asset.width_ft} × {asset.height_ft} ft · {asset.monthly_rate_inr == null ? 'rate not entered' : inr.format(asset.monthly_rate_inr) + ' / month'}</p><a className="mt-1 inline-block text-xs font-semibold text-indigo-800 underline" href={`https://maps.google.com/?q=${asset.latitude},${asset.longitude}`} target="_blank" rel="noreferrer">Inspect location pin</a></div><span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-900">{asset.status}</span></div><div className="mt-4 flex flex-wrap gap-2"><button onClick={() => void reviewAsset(asset, 'Approved')} className="rounded-lg bg-emerald-700 px-3 py-2 text-xs font-bold text-white">Approve listing</button><button onClick={() => void reviewAsset(asset, 'Under Review')} className="rounded-lg border border-amber-300 px-3 py-2 text-xs font-bold text-amber-900">Keep in review</button><button onClick={() => void reviewAsset(asset, 'Rejected')} className="rounded-lg border border-rose-300 px-3 py-2 text-xs font-bold text-rose-800">Reject</button></div></article>)}</div> : !assetsLoading ? <p className="mt-4 rounded-xl bg-slate-50 p-5 text-sm text-slate-600">No real vendor media submissions are waiting for review. Demo seed inventory is excluded from this queue.</p> : null}</section> : null}
      {view === 'orders' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="text-lg font-extrabold">New booking and checkout requests</h2><p className="mt-1 text-sm text-slate-500">Server-priced requests from customer checkout. Request totals are indicative until the media owner confirms availability and the final bill.</p>{ordersError && <p role="alert" className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{ordersError}</p>}{orders.length ? <div className="mt-4 space-y-3">{orders.map(row => <article key={row.order_id} className="rounded-xl border border-slate-200 p-4"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="font-extrabold">{row.order_id}</p><p className="mt-1 text-xs text-slate-500">{row.start_date} – {row.end_date} · {row.items?.length ?? 0} placement(s)</p>{row.items?.map((item: Record<string, any>) => <p key={item.asset_id} className="mt-1 text-xs">{item.title} · {item.area}</p>)}</div><div className="text-right"><span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-900">{row.status}</span><p className="mt-3 text-lg font-extrabold">{inr.format(row.total_inr)}</p><p className="text-[10px] text-slate-500">Indicative estimate · INR</p></div></div></article>)}</div> : !ordersError ? <p className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No customer booking requests yet.</p> : null}</section> : null}
      {view === 'enquiries' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div><p className="text-xs font-bold uppercase tracking-wide text-amber-700">Sales pipeline</p><h2 className="mt-1 text-lg font-extrabold">New enquiries</h2><p className="mt-1 text-sm text-slate-500">Public and staff-entered enquiries are kept in one queue with source and staff attribution.</p></div>
        <form onSubmit={submitManualEnquiry} className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-4"><h3 className="font-bold">Add an enquiry from a call or meeting</h3><div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3"><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Contact name" required minLength={2} value={manualEnquiry.contact_name} onChange={e => setManualEnquiry({ ...manualEnquiry, contact_name: e.target.value })} /><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Email" type="email" required value={manualEnquiry.contact_email} onChange={e => setManualEnquiry({ ...manualEnquiry, contact_email: e.target.value })} /><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Phone" type="tel" required minLength={8} value={manualEnquiry.contact_phone} onChange={e => setManualEnquiry({ ...manualEnquiry, contact_phone: e.target.value })} /><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Company (optional)" value={manualEnquiry.company_name} onChange={e => setManualEnquiry({ ...manualEnquiry, company_name: e.target.value })} /><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Placement code (optional)" value={manualEnquiry.asset_code} onChange={e => setManualEnquiry({ ...manualEnquiry, asset_code: e.target.value })} /><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Call notes / requirements" value={manualEnquiry.message} onChange={e => setManualEnquiry({ ...manualEnquiry, message: e.target.value })} /></div><button className="mt-3 rounded-lg bg-slate-950 px-4 py-2.5 text-sm font-bold text-white">Save enquiry</button></form>
        {enquiryNotice && <p role="status" className="mt-3 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900">{enquiryNotice}</p>}{enquiriesError && <p role="alert" className="mt-3 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{enquiriesError}</p>}{enquiries.length ? <div className="mt-4 space-y-3">{enquiries.map(row => <article key={row.id} className="rounded-xl border border-slate-200 p-4"><div className="flex flex-wrap justify-between gap-3"><div><p className="font-bold">{row.enquiry_code} · {row.contact_name} {row.company_name ? `· ${row.company_name}` : ''}</p><p className="mt-1 text-xs text-slate-500">{row.asset_code || 'General campaign enquiry'} · {row.contact_email} · {row.contact_phone}</p></div><span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-950">{row.status}</span></div><p className="mt-2 text-xs text-slate-500">{formatServerDateTime(row.created_at)}{row.estimate_total_inr ? ` · Indicative estimate ${inr.format(row.estimate_total_inr)}` : ''} · {row.source === 'staff_manual' ? `Entered by ${row.created_by_name || 'staff'} · ${row.created_by_role || 'staff role'}` : 'Public website'}</p>{row.message && <p className="mt-2 text-sm">{row.message}</p>}</article>)}</div> : !enquiriesError ? <p className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No enquiries yet.</p> : null}</section> : null}
      {view === 'banners' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-wide text-amber-700">Sales campaign creative</p><h2 className="mt-1 text-lg font-extrabold">Developer-managed banners</h2><p className="mt-1 text-sm text-slate-500">Banner status, placement and locality shared with the developer control plane.</p></div><Link href="/developer-portal" className="rounded-xl bg-slate-950 px-4 py-2.5 text-sm font-bold text-white">Manage banners</Link></div>{bannersError ? <p role="alert" className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{bannersError}</p> : salesBanners.length ? <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{salesBanners.map(banner => <article key={banner.id} className="overflow-hidden rounded-xl border border-slate-200"><img src={banner.image_url} alt="" className="h-36 w-full object-cover" /><div className="p-4"><div className="flex items-start justify-between gap-2"><h3 className="font-bold">{banner.title}</h3><span className={`rounded-full px-2 py-1 text-[10px] font-bold ${banner.status === 'Active' ? 'bg-emerald-100 text-emerald-900' : 'bg-slate-100 text-slate-600'}`}>{banner.status}</span></div><p className="mt-1 text-sm text-slate-500">{banner.location}</p><p className="mt-2 text-xs text-slate-400">{banner.placement} · {formatServerDate(banner.starts_at, 'No start date')}{banner.ends_at ? ` – ${formatServerDate(banner.ends_at)}` : ''}</p></div></article>)}</div> : <p className="mt-4 rounded-xl bg-slate-50 p-5 text-sm text-slate-600">No banners configured. Developers can create location-specific sales banners from the developer control plane.</p>}</section> : null}
      {view === 'modules' ? <section className="mt-5"><div className="rounded-2xl bg-slate-950 p-5 text-white sm:p-6"><p className="text-xs font-bold uppercase tracking-[.17em] text-lime-300">Section 7 · Role-based enterprise control plane</p><h2 className="mt-2 text-2xl font-extrabold">Admin modules</h2><p className="mt-2 max-w-3xl text-sm leading-6 text-slate-300">Role and permission checks remain enforced by the API. Status labels identify currently connected workflows and items that still need business data or integration.</p></div><div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{adminModules.map(([name, status, description], index) => <article key={name} className="rounded-xl border border-slate-200 bg-white p-4"><div className="flex items-start justify-between gap-2"><div><p className="text-[10px] font-bold uppercase tracking-wide text-slate-400">Module {index + 1}</p><h3 className="mt-1 font-bold">{name}</h3></div><span className={`rounded-full px-2.5 py-1 text-[10px] font-bold ${status === 'Connected' ? 'bg-emerald-100 text-emerald-900' : status === 'Partial' ? 'bg-amber-100 text-amber-900' : 'bg-slate-100 text-slate-600'}`}>{status}</span></div><p className="mt-2 text-xs leading-5 text-slate-600">{description}</p></article>)}</div></section> : null}
      {data ? <p className="mt-5 text-right text-xs text-slate-400">{data.period_start ? `Since ${data.period_start}` : 'All time'} · snapshot {formatServerDateTime(data.observed_at)}</p> : null}
    </div>
  </main>;
}

function DeveloperAccessLink() {
  const [allowed, setAllowed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/backend/developer/overview', { credentials: 'include', cache: 'no-store', signal: controller.signal })
      .then(response => { if (!controller.signal.aborted) setAllowed(response.ok); })
      .catch(() => undefined);
    return () => controller.abort();
  }, []);
  return allowed ? <Link href="/developer-portal" className="rounded-xl border border-cyan-300 bg-slate-950 px-4 py-2.5 text-sm font-bold text-cyan-100 hover:bg-slate-800">Developer control</Link> : null;
}
