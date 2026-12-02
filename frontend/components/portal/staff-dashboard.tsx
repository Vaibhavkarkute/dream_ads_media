'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Activity, BadgeCheck, Bell, BriefcaseBusiness, ClipboardList, LogOut, QrCode, RefreshCw, ShieldCheck, Users } from 'lucide-react';
import { ApiError, getCampaignOrders, getCampaignPaymentReview, getStaffWorkspace, reviewCampaignPayment, sendCampaignQuote, type CustomerOrder, type StaffWorkspaceSnapshot } from '../../lib/api-client';
import { NotificationInbox } from './notification-inbox';
import { GstRegisterExport, RefundDesk } from './finance-operations';
import { ProofReviewQueue, ReviewModerationQueue } from './operations-review';
import { formatServerDateTime } from '../../lib/server-time';
const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });

const roleLabels: Record<string, string> = {
  sales_manager: 'Sales Manager', sales_executive: 'Sales Executive', finance_manager: 'Finance Manager',
  accounts_executive: 'Accounts Executive', inventory_manager: 'Inventory Manager',
  led_operations_manager: 'LED Operations Manager', vendor_manager: 'Vendor Manager',
  campaign_manager: 'Campaign Manager', installation_staff: 'Installation Staff', customer_support: 'Customer Support', owner: 'Master Owner',
};

export function StaffDashboard() {
  const [data, setData] = useState<StaffWorkspaceSnapshot | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [campaignOrders, setCampaignOrders] = useState<CustomerOrder[]>([]);
  const [paymentReview, setPaymentReview] = useState<CustomerOrder[]>([]);
  const [queueError, setQueueError] = useState('');
  const [queueBusy, setQueueBusy] = useState('');
  const [queueNotice, setQueueNotice] = useState('');
  const [leadNotice, setLeadNotice] = useState('');
  const [lead, setLead] = useState({ contact_name: '', contact_email: '', contact_phone: '', company_name: '', asset_code: '', message: '' });
  async function refresh(signal?: AbortSignal) {
    setError('');
    try { setData(await getStaffWorkspace(signal)); }
    catch (reason) { if (reason instanceof DOMException && reason.name === 'AbortError') return; setError(reason instanceof ApiError && reason.status === 403 ? 'This account does not have staff workspace access.' : reason instanceof Error ? reason.message : 'Staff workspace could not be loaded.'); }
    finally { if (!signal?.aborted) setLoading(false); }
  }
  useEffect(() => { const controller = new AbortController(); void refresh(controller.signal); return () => controller.abort(); }, []);

  useEffect(() => {
    if (!data) return;
    const controller = new AbortController();
    setQueueError('');
    const jobs: Promise<void>[] = [];
    if (data.permissions.includes('manage:enquiries')) jobs.push(getCampaignOrders(controller.signal).then(setCampaignOrders).catch(reason => { if (!controller.signal.aborted) setQueueError(reason instanceof Error ? reason.message : 'Campaign requests could not be loaded.'); }));
    if (data.permissions.includes('manage:payments')) jobs.push(getCampaignPaymentReview(controller.signal).then(setPaymentReview).catch(reason => { if (!controller.signal.aborted) setQueueError(reason instanceof Error ? reason.message : 'Payment review queue could not be loaded.'); }));
    return () => controller.abort();
  }, [data]);

  async function advanceRequest(order: CustomerOrder) {
    setQueueBusy(order.order_id); setQueueError(''); setQueueNotice('');
    try {
      if (order.status === 'REQUEST_RECEIVED') await fetch('/api/backend/campaign-orders/' + encodeURIComponent(order.order_id) + '/status', { method: 'PATCH', credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status: 'IN_REVIEW' }) }).then(async response => { const payload = await response.json(); if (!response.ok) throw new Error(payload.detail || 'Request could not be opened.'); return payload; });
      else await sendCampaignQuote(order.order_id, order.total_inr);
      setQueueNotice(order.status === 'REQUEST_RECEIVED' ? 'Request moved into availability review.' : 'Availability confirmed and final quote sent to customer.');
      setCampaignOrders(await getCampaignOrders());
    } catch (reason) { setQueueError(reason instanceof Error ? reason.message : 'Request update failed.'); }
    finally { setQueueBusy(''); }
  }

  async function decidePayment(order: CustomerOrder, decision: 'VERIFIED' | 'REJECTED') {
    setQueueBusy(order.order_id); setQueueError(''); setQueueNotice('');
    try {
      await reviewCampaignPayment(order.order_id, decision, decision === 'VERIFIED' ? 'Receipt reconciled by finance staff.' : 'Payment receipt or reference could not be verified.');
      setQueueNotice(decision === 'VERIFIED' ? 'Payment verified. Bookings confirmed and GST tax invoices issued.' : 'Payment rejected; the customer can submit corrected details.');
      setPaymentReview(await getCampaignPaymentReview());
    } catch (reason) { setQueueError(reason instanceof Error ? reason.message : 'Payment review failed.'); }
    finally { setQueueBusy(''); }
  }

  async function signOut() {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' }).catch(() => undefined);
    window.location.assign('/auth/signin?portal=admin');
  }

  async function saveLead(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setLeadNotice(''); setQueueError('');
    try {
      const response = await fetch('/api/backend/enquiries/manual', { method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(lead) });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload?.detail || 'Enquiry could not be saved.');
      setLeadNotice(`${payload.enquiry_code} saved and attributed to ${data?.user.name || 'your staff account'}.`);
      setLead({ contact_name: '', contact_email: '', contact_phone: '', company_name: '', asset_code: '', message: '' });
    } catch (reason) { setQueueError(reason instanceof Error ? reason.message : 'Enquiry could not be saved.'); }
  }

  return <main className="min-h-screen bg-slate-100 px-4 py-7 text-slate-900 sm:px-8"><div className="mx-auto max-w-7xl">
    <header className="flex flex-wrap items-center justify-between gap-4"><Link href="/" className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center bg-slate-950 text-lg font-black text-lime-300">DA</span><span><strong className="block text-sm">DREAMS ADVERSTINGS</strong><span className="text-xs text-slate-500">Staff operations</span></span></Link><div className="flex flex-wrap gap-2"><Link href="/#qr-book" className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-bold"><QrCode size={14} />QR booking</Link><button onClick={() => void refresh()} disabled={loading} className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-bold"><RefreshCw size={14} className={loading ? 'animate-spin' : ''} />Refresh</button><button onClick={() => void signOut()} className="inline-flex items-center gap-2 rounded-lg bg-slate-950 px-3 py-2 text-xs font-bold text-white"><LogOut size={14} />Sign out</button></div></header>
    <section className="mt-6 rounded-2xl bg-gradient-to-br from-slate-950 to-indigo-950 p-6 text-white sm:p-8"><p className="text-xs font-bold uppercase tracking-[.17em] text-lime-300">Role-based enterprise workspace</p><h1 className="mt-3 text-3xl font-extrabold sm:text-4xl">Staff workbench</h1><p className="mt-3 max-w-2xl text-sm leading-6 text-slate-300">Your queues and financial visibility follow your assigned role and server-side permissions. Shared queue counts are not personal assignments.</p></section>
    {error ? <p role="alert" className="mt-5 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}<Link href="/auth/signin?portal=admin" className="ml-2 font-bold underline">Sign in again</Link></p> : null}
    {loading && !data ? <p role="status" className="mt-5 rounded-xl bg-white p-5 text-sm text-slate-500">Loading role and queue permissions…</p> : null}
    {data ? <>
      <section className="mt-5 grid gap-4 md:grid-cols-3"><article className="rounded-2xl border border-slate-200 bg-white p-5"><p className="text-xs font-bold uppercase tracking-wide text-slate-400">Signed-in staff member</p><h2 className="mt-2 text-xl font-extrabold">{data.user.name}</h2><p className="mt-1 text-sm text-slate-500">{data.user.email}</p></article><article className="rounded-2xl border border-slate-200 bg-white p-5"><p className="text-xs font-bold uppercase tracking-wide text-slate-400">Role</p><h2 className="mt-2 text-xl font-extrabold">{roleLabels[data.user.role] ?? data.user.role}</h2><p className="mt-1 text-sm text-slate-500">{data.permissions.length} server-enforced permissions</p></article><article className="rounded-2xl border border-slate-200 bg-white p-5"><p className="text-xs font-bold uppercase tracking-wide text-slate-400">Finance visibility</p><h2 className="mt-2 text-xl font-extrabold">{data.finance_access ? 'Granted by role' : 'Restricted'}</h2><p className="mt-1 text-sm text-slate-500">Amounts appear only when your role allows financial summaries.</p></article></section>
      <NotificationInbox />
      <section id="queues" className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="flex items-center gap-2"><ClipboardList size={18} className="text-indigo-700" /><h2 className="text-lg font-extrabold">Role queues</h2></div><p className="mt-1 text-sm text-slate-500">Operational items your role can access. Work assignment and personal ownership are not configured.</p>{data.queues.length ? <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">{data.queues.map((queue) => <article key={queue.key} className="rounded-xl border border-slate-200 p-4"><div className="flex items-center justify-between gap-3"><h3 className="font-bold">{queue.label}</h3><span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-extrabold text-indigo-900">{queue.count}</span></div><p className="mt-2 text-xs text-slate-500">{queue.scope}</p><p className="mt-4 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">Shared queue count · individual task view is not configured.</p></article>)}</div> : <p className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No operational queues are exposed for this role.</p>}</section>
      {queueError ? <p role="alert" className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{queueError}</p> : null}{queueNotice ? <p role="status" className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">{queueNotice}</p> : null}
      {data.permissions.includes('manage:enquiries') ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="text-lg font-extrabold">Campaign availability & quote review</h2><p className="mt-1 text-sm text-slate-500">Move new requests into review, then confirm availability and send the server-priced estimate as the final customer quote.</p><div className="mt-4 grid gap-3">{campaignOrders.filter(order => ['REQUEST_RECEIVED', 'IN_REVIEW'].includes(order.status)).map(order => <article key={order.order_id} className="rounded-xl border border-slate-200 p-4"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="font-extrabold">{order.order_id}</p><p className="mt-1 text-xs text-slate-500">{order.customer?.name || 'Customer'} · {order.customer?.email || 'No email'} · {order.start_date} – {order.end_date} · {order.items.length} placement(s)</p><p className="mt-1 text-sm">{order.items.map(item => item.title).join(' · ')}</p></div><div className="text-right"><span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-bold">{order.status.replaceAll('_', ' ')}</span><p className="mt-2 font-extrabold">{inr.format(order.total_inr)}</p></div></div><button type="button" disabled={queueBusy === order.order_id} onClick={() => void advanceRequest(order)} className="mt-3 min-h-10 rounded-lg bg-slate-950 px-4 text-xs font-bold text-white disabled:opacity-50">{queueBusy === order.order_id ? 'Saving…' : order.status === 'REQUEST_RECEIVED' ? 'Start availability review' : `Confirm availability & send quote · ${inr.format(order.total_inr)}`}</button></article>)}{!campaignOrders.some(order => ['REQUEST_RECEIVED', 'IN_REVIEW'].includes(order.status)) ? <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No campaign quote requests need action.</p> : null}</div>
        <form onSubmit={saveLead} className="mt-5 rounded-xl border border-indigo-200 bg-indigo-50/60 p-4"><h3 className="font-bold">Record a lead from a call or meeting</h3><p className="mt-1 text-xs text-slate-600">The account, role, and timestamp are attached automatically for the owner sales report.</p><div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-3"><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Contact name" required minLength={2} value={lead.contact_name} onChange={e => setLead({ ...lead, contact_name: e.target.value })} /><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Email" type="email" required value={lead.contact_email} onChange={e => setLead({ ...lead, contact_email: e.target.value })} /><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Phone" type="tel" required minLength={8} value={lead.contact_phone} onChange={e => setLead({ ...lead, contact_phone: e.target.value })} /><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Company (optional)" value={lead.company_name} onChange={e => setLead({ ...lead, company_name: e.target.value })} /><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Placement code (optional)" value={lead.asset_code} onChange={e => setLead({ ...lead, asset_code: e.target.value })} /><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Call notes / requirements" value={lead.message} onChange={e => setLead({ ...lead, message: e.target.value })} /></div><button className="mt-3 rounded-lg bg-indigo-950 px-4 py-2.5 text-sm font-bold text-white">Save enquiry</button>{leadNotice && <p role="status" className="mt-3 text-sm font-semibold text-emerald-800">{leadNotice}</p>}</form></section> : null}
      {data.permissions.includes('manage:payments') ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="text-lg font-extrabold">Payment verification</h2><p className="mt-1 text-sm text-slate-500">Verify actual cash received or reconcile the bank reference. Verification confirms the bookings, records the payments and issues a GST tax invoice per placement.</p><div className="mt-4 grid gap-3">{paymentReview.map(order => <article key={order.order_id} className="rounded-xl border border-amber-200 bg-amber-50/60 p-4"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="font-extrabold">{order.order_id} · {order.customer?.name || 'Customer'}</p><p className="mt-1 text-xs text-slate-600">{order.customer?.email || 'No email'} · {order.payment_method === 'CASH' ? 'Cash' : order.payment_method === 'RAZORPAY' ? 'Razorpay (captured after hold lapsed: refund or re-confirm)' : 'Bank transfer'}{order.payment_reference ? ` · ${order.payment_reference}` : ''}</p><p className="mt-1 text-xs text-slate-500">Campaign {order.start_date} – {order.end_date} · {order.booking_codes?.length ?? order.items.length} placement(s) · submitted {formatServerDateTime(order.payment_submitted_at, '—')}</p><p className="mt-2 text-xs font-semibold text-slate-700">{order.items.map(item => item.title).join(' · ')}</p></div><p className="text-lg font-extrabold">{inr.format(order.final_total_inr ?? order.total_inr)}</p></div><details className="mt-3 rounded-lg border border-amber-200 bg-white p-3"><summary className="cursor-pointer text-xs font-bold">Review bill breakdown</summary><div className="mt-3 grid gap-1 text-xs sm:grid-cols-2">{[['Media subtotal', order.pricing.subtotal_display], ['Installation', order.pricing.installation_total], ['Printing & production', Number(order.pricing.printing_total ?? 0) + Number(order.pricing.production_total ?? 0)], ['Platform fee', order.pricing.platform_commission], ['Taxable amount', order.pricing.taxable_amount], ['GST', order.pricing.gst_amount]].map(([label, amount]) => <p key={String(label)} className="flex justify-between gap-4 text-slate-600"><span>{String(label)}</span><strong>{inr.format(Number(amount ?? 0))}</strong></p>)}</div></details><div className="mt-3 flex flex-wrap gap-2"><button type="button" disabled={queueBusy === order.order_id} onClick={() => void decidePayment(order, 'VERIFIED')} className="min-h-10 rounded-lg bg-emerald-700 px-4 text-xs font-bold text-white disabled:opacity-50">Verify received</button><button type="button" disabled={queueBusy === order.order_id} onClick={() => void decidePayment(order, 'REJECTED')} className="min-h-10 rounded-lg border border-rose-300 bg-white px-4 text-xs font-bold text-rose-800 disabled:opacity-50">Reject / request correction</button></div></article>)}{!paymentReview.length ? <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No payment submissions are waiting for verification.</p> : null}</div></section> : null}
      {data.permissions.includes('manage:refunds') ? <RefundDesk /> : null}
      {data.permissions.includes('manage:invoices') ? <GstRegisterExport /> : null}
      {data.permissions.includes('verify:execution') ? <ProofReviewQueue /> : null}
      {data.permissions.includes('moderate:reviews') ? <ReviewModerationQueue /> : null}
      <section className="mt-5 grid gap-5 lg:grid-cols-[1.1fr_.9fr]"><article className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="font-extrabold">Permission summary</h2><p className="mt-1 text-sm text-slate-500">This list is computed from the server role matrix. Every protected API checks permission again.</p><div className="mt-4 flex flex-wrap gap-2">{data.permissions.map((permission) => <span key={permission} className="rounded-full bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-700">{permission}</span>)}</div>{data.permissions.length === 0 ? <p className="mt-4 text-sm text-slate-500">No permissions are assigned.</p> : null}</article><article className="rounded-2xl border border-amber-200 bg-amber-50 p-5 sm:p-6"><div className="flex items-center gap-2"><ShieldCheck size={18} className="text-amber-800" /><h2 className="font-extrabold text-amber-950">Operational data policy</h2></div><p className="mt-3 text-sm leading-6 text-amber-950">{data.note}</p><ul className="mt-4 grid gap-2 text-sm text-amber-950"><li className="flex gap-2"><Users size={16} />Customer and vendor records stay tenant-scoped.</li><li className="flex gap-2"><Activity size={16} />Sales counts include verified, realized transactions only.</li><li className="flex gap-2"><Bell size={16} />Notification delivery depends on configured providers.</li><li className="flex gap-2"><BriefcaseBusiness size={16} />Personal task assignment requires an approved task ledger.</li><li className="flex gap-2"><BadgeCheck size={16} />Sensitive owner actions require explicit permissions.</li></ul></article></section>
    </> : null}
  </div></main>;
}
