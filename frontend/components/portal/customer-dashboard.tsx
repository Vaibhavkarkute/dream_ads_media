'use client';

import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { Activity, ArrowUpRight, BadgeCheck, Bell, Bookmark, Building2, CalendarDays, FileText, LayoutDashboard, LogOut, MessageCircle, Plus, QrCode, RefreshCw, UserRound, Wallet } from 'lucide-react';
import { BookingReviewForm } from './booking-reviews';
import { ApiError, getCustomerBookings, getCustomerOrders, getCustomerProfile, getMyNotifications, markNotificationRead, type AccountNotifications, type CustomerBooking, type CustomerOrder, type CustomerProfile } from '../../lib/api-client';
import type { MediaAsset } from '../../types/marketplace';
import { InventoryBrowser } from '../marketplace/inventory-browser';
import { IssueReporter } from './issue-reporter';
import { CustomerOrderCard } from './customer-order-card';
import { SiteHeader } from '../site-header';
import { SiteFooter } from '../site-footer';
import { formatServerDateTime } from '../../lib/server-time';

const money = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });
const shortlistKey = 'dreams-campaign-shortlist-v1';
const tabs = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'inventory', label: 'Browse & order media', icon: Plus },
  { id: 'requests', label: 'Enquiries & quotations', icon: FileText },
  { id: 'bookings', label: 'Bookings & holds', icon: CalendarDays },
  { id: 'checkout', label: 'Review order & checkout', icon: Wallet },
  { id: 'payments', label: 'Bills & payments', icon: Wallet },
  { id: 'saved', label: 'Saved favourites', icon: Bookmark },
  { id: 'notifications', label: 'Notifications & support', icon: Bell },
  { id: 'account', label: 'Account details', icon: UserRound },
] as const;
type Tab = (typeof tabs)[number]['id'];

function dateRange(start: string, end: string) {
  const fmt = new Intl.DateTimeFormat('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
  return `${fmt.format(new Date(`${start}T00:00:00`))} – ${fmt.format(new Date(`${end}T00:00:00`))}`;
}

function Metric({ label, value, detail, icon: Icon }: { label: string; value: string; detail: string; icon: typeof Activity }) {
  return <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5"><div className="flex items-center justify-between gap-3"><p className="text-sm font-semibold text-slate-500">{label}</p><Icon size={18} className="text-indigo-700" /></div><p className="mt-4 text-2xl font-extrabold text-slate-950">{value}</p><p className="mt-1 text-xs text-slate-500">{detail}</p></article>;
}

function EmptyState({ title, message, action }: { title: string; message: string; action?: ReactNode }) {
  return <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 p-7 text-center"><h3 className="font-bold text-slate-900">{title}</h3><p className="mx-auto mt-2 max-w-xl text-sm leading-6 text-slate-600">{message}</p>{action ? <div className="mt-4 flex justify-center">{action}</div> : null}</div>;
}

export function CustomerDashboard() {
  const [activeTab, setActiveTab] = useState<Tab>('overview');
  const [orders, setOrders] = useState<CustomerOrder[]>([]);
  const [bookings, setBookings] = useState<CustomerBooking[]>([]);
  const [profile, setProfile] = useState<CustomerProfile | null>(null);
  const [notifications, setNotifications] = useState<AccountNotifications>({ unread_count: 0, items: [] });
  const [saved, setSaved] = useState<MediaAsset[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [signedOut, setSignedOut] = useState(false);
  const [notificationBusy, setNotificationBusy] = useState<number | null>(null);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setError('');
    const [ordersResult, bookingsResult, profileResult, notificationsResult] = await Promise.allSettled([getCustomerOrders(signal), getCustomerBookings(signal), getCustomerProfile(signal), getMyNotifications(signal)]);
    if (signal?.aborted) return;
    if (ordersResult.status === 'fulfilled') setOrders(ordersResult.value);
    if (bookingsResult.status === 'fulfilled') setBookings(bookingsResult.value);
    if (profileResult.status === 'fulfilled') setProfile(profileResult.value);
    if (notificationsResult.status === 'fulfilled') setNotifications(notificationsResult.value);
    if (ordersResult.status === 'rejected' || bookingsResult.status === 'rejected' || profileResult.status === 'rejected') {
      const reason = ordersResult.status === 'rejected' ? ordersResult.reason : bookingsResult.status === 'rejected' ? bookingsResult.reason : profileResult.status === 'rejected' ? profileResult.reason : null;
      setError(reason instanceof ApiError && reason.status === 401 ? 'Your session expired. Sign in again to access your private campaign records.' : reason instanceof Error ? reason.message : 'Some campaign data could not be loaded.');
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    if (query.get('view') === 'inventory') setActiveTab('inventory');
    else if (query.get('view') === 'checkout') setActiveTab('checkout');
    else if (query.get('view') === 'requests' || query.get('order_id')) setActiveTab('requests');
    const controller = new AbortController();
    try {
      const raw = window.sessionStorage.getItem(shortlistKey);
      const parsed: unknown = raw ? JSON.parse(raw) : [];
      if (Array.isArray(parsed)) setSaved(parsed as MediaAsset[]);
    } catch { setSaved([]); }
    void refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  async function signOut() {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' }).catch(() => undefined);
    setSignedOut(true);
    window.location.assign('/auth/signin?portal=customer');
  }

  async function markReadNotification(id: number) {
    setNotificationBusy(id);
    setError('');
    try {
      await markNotificationRead(id);
      setNotifications(current => ({
        unread_count: Math.max(0, current.unread_count - 1),
        items: current.items.map(item => item.id === id ? { ...item, is_read: true } : item),
      }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Notification could not be updated.');
    } finally {
      setNotificationBusy(null);
    }
  }

  const requestCount = orders.length;
  const activeCount = bookings.filter((booking) => ['Confirmed', 'In Execution'].includes(booking.status)).length;
  const confirmedCount = bookings.filter((booking) => ['Confirmed', 'In Execution', 'Completed'].includes(booking.status)).length;

  return <main className="customer-portal min-h-screen text-slate-900">
    <SiteHeader customerName={profile?.full_name} customerPortal onCustomerTab={(tab) => setActiveTab(tab)} />
    <div className="mx-auto grid max-w-[1440px] gap-6 px-4 py-6 sm:px-7 md:grid-cols-[245px_minmax(0,1fr)] xl:gap-8">
      <aside className="customer-sidebar h-fit rounded-2xl p-4 text-white shadow-lg md:sticky md:top-5"><div className="customer-sidebar__identity"><div className="flex items-center gap-3"><span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-lime-300 text-sm font-black text-slate-950">{(profile?.full_name || 'DA').split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase()}</span><span className="min-w-0"><strong className="block truncate text-sm">{profile?.full_name || 'Customer account'}</strong><span className="block truncate text-[11px] text-slate-300">{profile?.company_name || 'Advertiser workspace'}</span></span></div><p className="mt-4 text-[10px] font-bold uppercase tracking-[.17em] text-lime-300">Your account</p><p className="mt-1 text-xs leading-5 text-slate-300">Browse placements, review campaign orders, pay and track bookings here.</p></div><nav className="customer-sidebar__nav mt-4 grid grid-cols-2 gap-1 md:grid-cols-1" aria-label="Customer account navigation">{tabs.map(({ id, label, icon: Icon }) => <button key={id} type="button" onClick={() => setActiveTab(id)} aria-current={activeTab === id ? 'page' : undefined} className={`flex min-h-10 items-center gap-2.5 rounded-lg px-3 text-left text-xs font-semibold ${activeTab === id ? 'is-active' : 'text-slate-300 hover:bg-white/10 hover:text-white'}`}><Icon size={15} />{label}{id === 'saved' && saved.length ? <span className="ml-auto rounded-full bg-white/15 px-2 py-0.5 text-[10px]">{saved.length}</span> : null}</button>)}</nav><div className="mt-5 grid gap-2 sm:grid-cols-2 md:grid-cols-1"><button type="button" onClick={() => setActiveTab('inventory')} className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-lime-300 px-3 text-xs font-bold text-slate-950 hover:bg-lime-200"><Plus size={14} />Browse Pune media</button><Link href="/customer-portal/estimate-tool" className="inline-flex min-h-10 items-center justify-center rounded-lg border border-white/20 px-3 text-xs font-bold hover:bg-white/10">Build an estimate</Link><button type="button" onClick={() => setActiveTab('inventory')} className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-white/20 px-3 text-xs font-bold hover:bg-white/10"><QrCode size={14} />Scan a placement QR</button><button onClick={() => void signOut()} disabled={signedOut} className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-white/20 px-3 text-xs font-bold text-slate-200 hover:bg-white/10"><LogOut size={14} />Sign out</button></div></aside>
      <section className="min-w-0">
        <header className="customer-welcome rounded-2xl p-6 text-white sm:p-8"><p className="text-xs font-bold uppercase tracking-[.18em] text-lime-300">Customer account</p><div className="mt-3 flex flex-wrap items-end justify-between gap-4"><div><h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">Welcome back{profile?.full_name ? `, ${profile.full_name.split(' ')[0]}` : ''}</h1><p className="mt-3 max-w-2xl text-sm leading-6 text-slate-300">Your campaign activity, saved locations and booking updates in one place.</p></div><button type="button" onClick={() => void refresh()} disabled={loading} className="inline-flex items-center gap-2 rounded-lg border border-white/25 bg-white/10 px-4 py-2.5 text-xs font-bold hover:bg-white/15 disabled:opacity-60"><RefreshCw size={15} className={loading ? 'animate-spin' : ''} />Refresh records</button></div></header>
        {activeTab === 'inventory' ? <div className="customer-inventory-shell mt-5 rounded-2xl bg-slate-950 p-3 text-white sm:p-5"><InventoryBrowser embedded onOrderCreated={() => { void refresh(); setActiveTab('checkout'); }} /></div> : null}
        {error ? <div role="alert" className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}<Link className="ml-2 font-bold underline" href="/auth/signin?portal=customer">Sign in</Link></div> : null}
        {loading ? <div role="status" className="mt-5 rounded-xl bg-white p-5 text-sm text-slate-500">Loading your private campaign records…</div> : null}
        <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4"><Metric label="Campaign requests" value={String(requestCount)} detail="Persisted requests" icon={FileText} /><Metric label="Active campaigns" value={String(activeCount)} detail="Confirmed or executing bookings" icon={Activity} /><Metric label="Confirmed bookings" value={String(confirmedCount)} detail="Confirmed, executing or completed" icon={BadgeCheck} /><Metric label="Saved placements" value={String(saved.length)} detail="This browser session" icon={Bookmark} /></div>
        {activeTab === 'overview' ? <div className="mt-5 grid gap-5 xl:grid-cols-[1.2fr_.8fr]"><article className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className="text-lg font-extrabold">Recent campaign requests</h2><p className="mt-1 text-sm text-slate-500">Order requests are not bookings until availability and terms are approved.</p></div><button onClick={() => setActiveTab('requests')} className="inline-flex items-center gap-1 text-xs font-bold text-indigo-800">View requests <ArrowUpRight size={14} /></button></div>{orders.length ? <div className="mt-4 grid gap-3">{orders.slice(0, 3).map((order) => <OrderCard key={order.order_id} order={order} onOpen={setActiveTab} />)}</div> : <div className="mt-4"><EmptyState title="No campaign requests yet" message="Select placements in the marketplace and submit a request to start a quote conversation." action={<button type="button" onClick={() => setActiveTab('inventory')} className="rounded-lg bg-slate-950 px-4 py-2.5 text-xs font-bold text-white">Browse Pune placements</button>} /></div>}</article><article className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="text-lg font-extrabold">Your next steps</h2><div className="mt-4 grid gap-3"><button type="button" onClick={() => setActiveTab('saved')} className="rounded-xl border border-slate-200 p-4 text-left transition hover:border-indigo-300 hover:bg-indigo-50/40"><strong className="text-sm">Shortlist the right locations</strong><span className="mt-1 block text-xs leading-5 text-slate-500">{saved.length} placements saved in this browser.</span></button><Link href="/customer-portal/estimate-tool" className="rounded-xl border border-slate-200 p-4 transition hover:border-indigo-300 hover:bg-indigo-50/40"><strong className="text-sm">Estimate campaign costs</strong><span className="mt-1 block text-xs leading-5 text-slate-500">Review media, service and tax components.</span></Link><button type="button" onClick={() => setActiveTab('notifications')} className="rounded-xl border border-slate-200 p-4 text-left transition hover:border-indigo-300 hover:bg-indigo-50/40"><strong className="text-sm">Ask about a booking or invoice</strong><span className="mt-1 block text-xs leading-5 text-slate-500">Open your support requests and campaign updates.</span></button></div></article></div> : null}
        {activeTab === 'requests' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="text-lg font-extrabold">Enquiries & quotations</h2><p className="mt-1 text-sm text-slate-500">Track order review and confirmed quotes before checkout.</p><div className="mt-4 grid gap-3">{orders.length ? orders.map(order => <OrderCard key={order.order_id} order={order} onOpen={setActiveTab} current="requests" />) : <EmptyState title="No requests to review" message="Your submitted media requests will appear here." action={<button type="button" onClick={() => setActiveTab('inventory')} className="rounded-lg bg-indigo-950 px-4 py-2.5 text-xs font-bold text-white">Browse Pune media</button>} />}</div></section> : null}
        {activeTab === 'checkout' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="text-lg font-extrabold">Review order & checkout</h2><p className="mt-1 text-sm text-slate-500">Review placement, campaign dates and final quote. After you submit cash or bank transfer details, staff will reconcile payment and confirm your booking.</p><div className="mt-4 grid gap-4">{orders.length ? orders.map(order => <CustomerOrderCard key={order.order_id} order={order} customer={profile} view="checkout" onUpdated={updated => setOrders(current => current.map(item => item.order_id === updated.order_id ? updated : item))} />) : <EmptyState title="No orders ready to review" message="Add media to your campaign from the marketplace. Staff availability review and a final quote happen before checkout." action={<button type="button" onClick={() => setActiveTab('inventory')} className="rounded-lg bg-slate-950 px-4 py-2.5 text-xs font-bold text-white">Open marketplace</button>} />}</div></section> : null}
        {activeTab === 'requests' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="text-lg font-extrabold">Campaign requests & checkout</h2><p className="mt-1 text-sm text-slate-500">Track each request here. Checkout opens only after the team confirms dates and sends a final quote. Submitted cash or bank payments move to the staff verification queue.</p><div className="mt-4 grid gap-4">{orders.length ? orders.map((order) => <CustomerOrderCard key={order.order_id} order={order} customer={profile} onUpdated={(updated) => setOrders((current) => current.map((item) => item.order_id === updated.order_id ? updated : item))} />) : <EmptyState title="No requests to review" message="Your submitted campaign requests will appear here. A request is not an approved quotation or confirmed booking." action={<Link href="/customer-portal?view=inventory" className="rounded-lg bg-indigo-950 px-4 py-2.5 text-xs font-bold text-white">Browse Pune media</Link>} />}</div></section> : null}
        {activeTab === 'bookings' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="text-lg font-extrabold">Confirmed bookings and temporary holds</h2><p className="mt-1 text-sm text-slate-500">Live booking service records for this signed-in customer.</p><div className="mt-4 grid gap-3">{bookings.length ? bookings.map((booking) => <article key={booking.booking_id} className="rounded-xl border border-slate-200 p-4"><div className="flex flex-wrap justify-between gap-2"><div><p className="font-bold">{booking.booking_id} · {booking.asset_id}</p><p className="mt-1 text-xs text-slate-500">{dateRange(booking.start_date, booking.end_date)}</p></div><span className="h-fit rounded-full bg-slate-100 px-3 py-1 text-xs font-bold">{booking.status}</span></div>{booking.status === 'Payment Pending' && booking.hold_expires_at ? <p className="mt-3 rounded-lg bg-amber-50 p-3 text-xs text-amber-900">Temporary hold expires {formatServerDateTime(booking.hold_expires_at)}.</p> : null}<p className="mt-3 text-sm font-semibold">Current quoted total: {money.format(booking.grand_total ?? booking.total_payable)}</p>{booking.status === 'Completed' ? <BookingReviewForm bookingCode={booking.booking_id} /> : null}</article>) : <EmptyState title="No bookings or holds yet" message="When an authorized booking is created, its status and dates will appear here. Campaign requests remain separate until approved." action={<Link href="/customer-portal?view=inventory" className="rounded-lg bg-indigo-950 px-4 py-2.5 text-xs font-bold text-white">Explore media</Link>} />}</div></section> : null}
        {activeTab === 'payments' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-2"><div><h2 className="text-lg font-extrabold">Bills & payment receipts</h2><p className="mt-1 text-sm text-slate-500">See the itemized quote, taxes and payment status. Proforma bills can be saved as PDF; finance issues GST invoices after reconciliation.</p></div><span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-900">{orders.filter(order => order.final_total_inr != null).length} bills</span></div><div className="mt-4 grid gap-4">{orders.filter(order => order.final_total_inr != null).length ? orders.filter(order => order.final_total_inr != null).map(order => <CustomerOrderCard key={order.order_id} order={order} customer={profile} view="bill" onUpdated={(updated) => setOrders(current => current.map(item => item.order_id === updated.order_id ? updated : item))} />) : <EmptyState title="No bill has been issued yet" message="Your bill appears after staff review and final quotation. Review campaign requests to check the quote status." action={<button type="button" onClick={() => setActiveTab('requests')} className="rounded-lg bg-slate-950 px-4 py-2.5 text-xs font-bold text-white">Review quotations</button>} />}</div></section> : null}
        {activeTab === 'saved' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="text-lg font-extrabold">Saved placements</h2><p className="mt-1 text-sm text-slate-500">Your shortlist is stored in this browser session.</p>{saved.length ? <div className="mt-4 grid gap-3 sm:grid-cols-2">{saved.map((asset) => <article key={asset.id} className="rounded-xl border border-slate-200 p-4"><p className="font-bold">{asset.title}</p><p className="mt-1 text-xs text-slate-500">{asset.area}, {asset.city} · {asset.width_ft} × {asset.height_ft} ft</p><p className="mt-2 text-sm font-extrabold">{money.format(asset.display_cost_pm)} / month</p></article>)}</div> : <div className="mt-4"><EmptyState title="Your shortlist is empty" message="Save placements from the marketplace to compare them here." action={<Link href="/customer-portal?view=inventory" className="rounded-lg bg-indigo-950 px-4 py-2.5 text-xs font-bold text-white">Compare Pune media</Link>} /></div>}</section> : null}
        {activeTab === 'notifications' ? <section className="mt-5 grid gap-5 lg:grid-cols-2"><article className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="flex items-center justify-between gap-2"><div className="flex items-center gap-2"><Bell size={18} className="text-indigo-700" /><h2 className="font-extrabold">Notifications</h2></div><span className="rounded-full bg-lime-100 px-3 py-1 text-xs font-bold">{notifications.unread_count} unread</span></div>{notifications.items.length ? <div className="mt-4 space-y-2">{notifications.items.map(item=><article key={item.id} className={`rounded-xl border p-4 ${item.is_read?'border-slate-200 bg-white':'border-indigo-200 bg-indigo-50/60'}`}><div className="flex items-start justify-between gap-3"><div><h3 className="text-sm font-bold">{item.title}</h3><p className="mt-1 text-xs leading-5 text-slate-600">{item.body}</p><p className="mt-2 text-[10px] text-slate-400">{formatServerDateTime(item.created_at)}</p></div>{!item.is_read?<button type="button" disabled={notificationBusy===item.id} className="shrink-0 text-xs font-bold text-indigo-800 underline disabled:opacity-50" onClick={()=>void markReadNotification(item.id)}>{notificationBusy===item.id?'Saving…':'Mark read'}</button>:null}</div></article>)}</div>:<div className="mt-4"><EmptyState title="You are all caught up" message="Booking holds, quote updates and staff payment decisions will appear here." /></div>}</article><article className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="flex items-center gap-2"><MessageCircle size={18} className="text-indigo-700" /><h2 className="font-extrabold">Support</h2></div><p className="mt-3 text-sm leading-6 text-slate-600">Contact the DreamsAdverstings team for availability confirmation, quotation review, payment reconciliation or invoice support.</p><a href="mailto:hello@dreamsadverstings.in?subject=Customer%20campaign%20support" className="mt-4 inline-flex min-h-10 items-center gap-2 rounded-lg bg-slate-950 px-4 text-xs font-bold text-white">Email campaign support <ArrowUpRight size={14} /></a><IssueReporter /></article></section> : null}
        {activeTab === 'account' ? <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-lime-100 text-slate-900"><UserRound size={19} /></span><div><h2 className="text-lg font-extrabold">Account details</h2><p className="text-sm text-slate-500">Your profile information connected to this customer account.</p></div></div>{profile ? <div className="mt-5 grid gap-3 sm:grid-cols-2">{[{label:'Name', value:profile.full_name || 'Not provided', icon:UserRound},{label:'Email', value:profile.email || 'Not provided', icon:MessageCircle},{label:'Company', value:profile.company_name || 'Not provided', icon:Building2},{label:'Phone verification', value:profile.phone_verified ? 'Verified' : 'Not verified', icon:BadgeCheck},{label:'GST details', value:profile.gstin_on_file ? 'GSTIN on file' : 'Not provided', icon:FileText}].map(({label,value,icon:Icon}) => <article key={label} className="rounded-xl border border-slate-200 bg-slate-50 p-4"><div className="flex items-center gap-2 text-xs font-semibold text-slate-500"><Icon size={15} />{label}</div><p className="mt-2 break-words text-sm font-bold text-slate-900">{value}</p></article>)}</div> : <EmptyState title="Profile details unavailable" message="Your private profile could not be loaded. Refresh records or sign in again." />}</section> : null}
      </section>
    </div>
    <SiteFooter />
  </main>;
}

/** Where an order stands and where the customer should go next, from its live status. */
function orderProgress(order: CustomerOrder): { note: string; action: string; tab: Tab; tone: 'info' | 'good' | 'warn' } {
  const invoices = order.invoices?.length ?? 0;
  const credits = order.refunds?.filter(refund => refund.status === 'Processed').length ?? 0;
  const pendingRefunds = order.refunds?.filter(refund => refund.status === 'Refund Pending').length ?? 0;
  switch (order.status) {
    case 'PAYMENT_VERIFIED': {
      const extras = [credits ? `${credits} credit note${credits === 1 ? '' : 's'}` : '', pendingRefunds ? `${pendingRefunds} refund${pendingRefunds === 1 ? '' : 's'} in progress` : ''].filter(Boolean);
      return { note: `Paid and booked. ${invoices} GST invoice${invoices === 1 ? '' : 's'} issued${extras.length ? ` · ${extras.join(' · ')}` : ''}.`, action: 'View invoices', tab: 'payments', tone: 'good' };
    }
    case 'PAYMENT_REVIEW':
      return { note: 'Payment submitted. Finance is reconciling it; your invoices are issued once it is verified.', action: 'View bill', tab: 'payments', tone: 'info' };
    case 'QUOTATION_SENT':
      return order.payment_status === 'REJECTED'
        ? { note: `Payment could not be verified${order.payment_review_note ? `: ${order.payment_review_note}` : ''}. Submit the payment details again.`, action: 'Review order & checkout', tab: 'checkout', tone: 'warn' }
        : { note: 'Final quote ready. Reserve the media and pay to confirm the booking.', action: 'Review order & checkout', tab: 'checkout', tone: 'info' };
    case 'CANCELLED':
      return { note: credits ? 'Cancelled and refunded. Your credit notes are with your bills.' : (order.payment_review_note || 'This campaign request was cancelled.'), action: credits ? 'View bills' : 'View request', tab: credits ? 'payments' : 'requests', tone: 'warn' };
    case 'DECLINED':
      return { note: order.payment_review_note || order.message || 'This request was declined.', action: 'View request', tab: 'requests', tone: 'warn' };
    case 'IN_REVIEW':
      return { note: 'The team is confirming placement dates and terms. Checkout opens once a final quote is sent.', action: 'Track request', tab: 'requests', tone: 'info' };
    default:
      return { note: order.message || 'Request received. The team will confirm dates and final pricing before checkout.', action: 'Track request', tab: 'requests', tone: 'info' };
  }
}

function OrderCard({ order, onOpen, current }: { order: CustomerOrder; onOpen: (tab: Tab) => void; current?: Tab }) {
  const progress = orderProgress(order);
  const toneClass = progress.tone === 'good' ? 'text-emerald-800' : progress.tone === 'warn' ? 'text-amber-900' : 'text-slate-600';
  return <article className="rounded-xl border border-slate-200 p-4"><div className="flex flex-wrap items-start justify-between gap-3"><div><p className="font-extrabold">{order.order_id}</p><p className="mt-1 text-xs text-slate-500">{dateRange(order.start_date, order.end_date)}</p></div><span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-bold text-indigo-900">{order.status.replaceAll('_', ' ')}</span></div><p className="mt-3 text-sm font-semibold">{order.items.length} selected placement{order.items.length === 1 ? '' : 's'} · {order.final_total_inr == null ? `indicative estimate ${money.format(order.total_inr)}` : `final quote ${money.format(order.final_total_inr)}`}</p><ul className="mt-2 grid gap-1 text-xs text-slate-600 sm:grid-cols-2">{order.items.slice(0, 6).map((item) => <li key={item.asset_id}>• {item.title} · {item.area}</li>)}</ul><p className={`mt-3 text-xs font-semibold leading-5 ${toneClass}`}>{progress.note}</p>{progress.tab !== current ? <button type="button" onClick={() => onOpen(progress.tab)} className="mt-3 rounded-lg bg-slate-950 px-4 py-2.5 text-xs font-bold text-white">{progress.action}</button> : null}</article>;
}
