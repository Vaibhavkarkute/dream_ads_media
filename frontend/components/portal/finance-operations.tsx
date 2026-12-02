'use client';

import { useEffect, useState } from 'react';
import { Download, ReceiptIndianRupee, Undo2 } from 'lucide-react';
import { ApiError, decideRefund, getRefunds, gstRegisterUrl, requestRefund, type RefundSummary } from '../../lib/api-client';

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 2, maximumFractionDigits: 2 });
const message = (reason: unknown, fallback: string) => reason instanceof ApiError || reason instanceof Error ? reason.message : fallback;

function isoDate(date: Date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

type BookingChoice = 'auto' | 'cancel' | 'keep';
type RefundForm = { order_id: string; amount_inr: string; reason: string; bookings: BookingChoice };
const EMPTY_REFUND: RefundForm = { order_id: '', amount_inr: '', reason: '', bookings: 'auto' };
const BOOKING_CHOICE: Record<BookingChoice, boolean | null> = { auto: null, cancel: true, keep: false };

/** Finance refund desk: initiate refunds against verified payments and record their completion (credit notes). */
export function RefundDesk() {
  const [refunds, setRefunds] = useState<RefundSummary[]>([]);
  const [form, setForm] = useState<RefundForm>(EMPTY_REFUND);
  const [references, setReferences] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function load(signal?: AbortSignal) {
    try { const rows = await getRefunds(undefined, signal); setRefunds(Array.isArray(rows) ? rows : []); }
    catch (reason) { if (!signal?.aborted) setError(message(reason, 'Refunds could not be loaded.')); }
  }
  useEffect(() => { const controller = new AbortController(); void load(controller.signal); return () => controller.abort(); }, []);

  async function initiate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setNotice(''); setBusy('new');
    try {
      const result = await requestRefund({ order_id: form.order_id.trim(), amount_inr: Number(form.amount_inr), reason: form.reason.trim(), cancel_bookings: BOOKING_CHOICE[form.bookings] });
      setNotice(result.provider === 'razorpay' ? 'Refund sent to Razorpay. It completes automatically when Razorpay confirms it.' : 'Refund recorded. Mark it processed after the money is returned.');
      setForm(EMPTY_REFUND);
      await load();
    } catch (reason) { setError(message(reason, 'Refund could not be initiated.')); }
    finally { setBusy(''); }
  }

  async function decide(refund: RefundSummary, status: 'Processed' | 'Failed') {
    setError(''); setNotice(''); setBusy(String(refund.refund_id));
    try {
      const updated = await decideRefund(refund.refund_id, status, references[refund.refund_id]?.trim() || undefined);
      setNotice(status === 'Processed' ? `Refund processed · credit note ${updated.credit_note_number}.` : 'Refund marked failed.');
      await load();
    } catch (reason) { setError(message(reason, 'Refund update failed.')); }
    finally { setBusy(''); }
  }

  const pending = refunds.filter(refund => refund.status === 'Refund Pending');
  return <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6" aria-labelledby="refund-desk">
    <div className="flex items-center gap-2"><Undo2 size={18} className="text-indigo-700" /><h2 id="refund-desk" className="text-lg font-extrabold">Refunds & credit notes</h2></div>
    <p className="mt-1 text-sm text-slate-500">Refunds are capped at the verified, not-yet-refunded amount and split across the campaign's payments. Processing a refund issues its GST credit note; bookings are closed only when you choose to cancel them.</p>
    <form onSubmit={initiate} className="mt-4 grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:grid-cols-2 xl:grid-cols-4">
      <input required value={form.order_id} onChange={event => setForm({ ...form, order_id: event.target.value.toUpperCase() })} placeholder="Campaign order (COR-…)" pattern="COR-[A-Z0-9]+" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" />
      <input required type="number" min="0.01" step="0.01" value={form.amount_inr} onChange={event => setForm({ ...form, amount_inr: event.target.value })} placeholder="Amount (₹)" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" />
      <input required minLength={5} maxLength={1000} value={form.reason} onChange={event => setForm({ ...form, reason: event.target.value })} placeholder="Reason (shared with the customer)" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm xl:col-span-2" />
      <label className="grid gap-1 text-xs font-semibold text-slate-600 sm:col-span-2">Bookings
        <select value={form.bookings} onChange={event => setForm({ ...form, bookings: event.target.value as BookingChoice })} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-normal text-slate-900">
          <option value="auto">Cancel only if this refunds the full amount (recommended)</option>
          <option value="cancel">Cancel the bookings (customer cancellation, fee retained)</option>
          <option value="keep">Keep the campaign running (goodwill credit)</option>
        </select></label>
      <button disabled={busy === 'new'} className="rounded-lg bg-slate-950 px-4 py-2.5 text-sm font-bold text-white disabled:opacity-50 sm:col-span-2 xl:col-span-2">{busy === 'new' ? 'Saving…' : 'Initiate refund'}</button>
    </form>
    {error ? <p role="alert" className="mt-3 text-sm text-rose-700">{error}</p> : null}
    {notice ? <p role="status" className="mt-3 text-sm font-semibold text-emerald-800">{notice}</p> : null}
    <div className="mt-4 grid gap-3">{pending.map(refund => <article key={refund.refund_id} className="rounded-xl border border-amber-200 bg-amber-50/60 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="font-extrabold">{refund.campaign_order_id} · refund #{refund.refund_id}</p><p className="mt-1 text-xs text-slate-600">{refund.reason}{refund.provider_reference ? ` · provider ${refund.provider_reference}` : ''}</p></div><p className="text-lg font-extrabold">{inr.format(refund.amount_inr)}</p></div>
      <div className="mt-3 flex flex-wrap gap-2"><input value={references[refund.refund_id] ?? ''} onChange={event => setReferences({ ...references, [refund.refund_id]: event.target.value.slice(0, 128) })} placeholder="Bank / UTR reference" className="min-h-10 flex-1 rounded-lg border border-slate-300 bg-white px-3 text-sm" />
        <button type="button" disabled={busy === String(refund.refund_id)} onClick={() => void decide(refund, 'Processed')} className="min-h-10 rounded-lg bg-emerald-700 px-4 text-xs font-bold text-white disabled:opacity-50">Mark processed</button>
        <button type="button" disabled={busy === String(refund.refund_id)} onClick={() => void decide(refund, 'Failed')} className="min-h-10 rounded-lg border border-rose-300 bg-white px-4 text-xs font-bold text-rose-800 disabled:opacity-50">Mark failed</button></div>
    </article>)}{!pending.length ? <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No refunds are waiting to be processed.</p> : null}</div>
    {refunds.some(refund => refund.status !== 'Refund Pending') ? <details className="mt-3 rounded-lg border border-slate-200 p-3 text-xs"><summary className="cursor-pointer font-bold">Completed refunds</summary><ul className="mt-2 grid gap-1">{refunds.filter(refund => refund.status !== 'Refund Pending').map(refund => <li key={refund.refund_id} className="flex flex-wrap justify-between gap-2 text-slate-600"><span>{refund.campaign_order_id} · {refund.status}{refund.credit_note_number ? ` · ${refund.credit_note_number}` : ''}</span><strong>{inr.format(refund.amount_inr)}</strong></li>)}</ul></details> : null}
  </section>;
}

/** Download the GST register (tax invoices and credit notes) for GSTR-1 preparation. */
export function GstRegisterExport() {
  const today = new Date();
  const [range, setRange] = useState({ from: isoDate(new Date(today.getFullYear(), today.getMonth(), 1)), to: isoDate(today) });
  const valid = range.from && range.to && range.from <= range.to;
  return <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6" aria-labelledby="gst-register">
    <div className="flex items-center gap-2"><ReceiptIndianRupee size={18} className="text-indigo-700" /><h2 id="gst-register" className="text-lg font-extrabold">GST register export</h2></div>
    <p className="mt-1 text-sm text-slate-500">Tax invoices and credit notes with GSTIN, place of supply, SAC and the CGST/SGST/IGST split, ready for your CA&apos;s GSTR-1 filing.</p>
    <div className="mt-4 flex flex-wrap items-end gap-3">
      <label className="text-xs font-semibold text-slate-600">From<input type="date" value={range.from} onChange={event => setRange({ ...range, from: event.target.value })} className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm" /></label>
      <label className="text-xs font-semibold text-slate-600">To<input type="date" value={range.to} onChange={event => setRange({ ...range, to: event.target.value })} className="mt-1 block rounded-lg border border-slate-300 px-3 py-2 text-sm" /></label>
      <a href={valid ? gstRegisterUrl(range.from, range.to) : undefined} aria-disabled={!valid} className={`inline-flex min-h-10 items-center gap-2 rounded-lg px-4 text-sm font-bold ${valid ? 'bg-slate-950 text-white' : 'pointer-events-none bg-slate-200 text-slate-500'}`}><Download size={15} />Download CSV</a>
    </div>
  </section>;
}
