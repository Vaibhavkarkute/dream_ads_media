'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { BadgeCheck, Clock3, CreditCard, FileText, Printer, ShieldCheck } from 'lucide-react';
import { ApiError, createRazorpayOrder, getPaymentConfig, reserveCustomerHold, submitCustomerCheckout, verifyRazorpayPayment, type CustomerOrder, type CustomerProfile, type PaymentConfig } from '../../lib/api-client';
import { formatServerDateTime, formatServerTimeOfDay } from '../../lib/server-time';

type RazorpayResponse = { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string };
type RazorpayCheckout = { open: () => void; on: (event: string, handler: (response: { error?: { description?: string } }) => void) => void };
declare global { interface Window { Razorpay?: new (options: Record<string, unknown>) => RazorpayCheckout } }

let paymentConfigRequest: Promise<PaymentConfig | null> | null = null;
function loadPaymentConfig() {
  // One request per page; online payment simply stays hidden if the API or provider is unavailable.
  paymentConfigRequest ??= getPaymentConfig().catch(() => null);
  return paymentConfigRequest;
}

function loadRazorpayScript(): Promise<boolean> {
  if (window.Razorpay) return Promise.resolve(true);
  return new Promise(resolve => {
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.async = true;
    script.onload = () => resolve(Boolean(window.Razorpay));
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

const money = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });
const billMoney = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function CustomerOrderCard({ order, onUpdated, customer, view = 'all' }: { order: CustomerOrder; onUpdated: (order: CustomerOrder) => void; customer?: CustomerProfile | null; view?: 'all' | 'checkout' | 'bill' }) {
  const [method, setMethod] = useState<'CASH' | 'BANK_TRANSFER'>('CASH');
  const [reference, setReference] = useState('');
  const [busy, setBusy] = useState(false);
  const [holdBusy, setHoldBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const finalTotal = order.final_total_inr ?? null;
  const [onlineEnabled, setOnlineEnabled] = useState(false);
  const [onlineBusy, setOnlineBusy] = useState(false);
  const checkoutOpen = order.status === 'QUOTATION_SENT' && finalTotal != null;
  useEffect(() => {
    if (!checkoutOpen) return;
    let active = true;
    void loadPaymentConfig().then(config => { if (active) setOnlineEnabled(Boolean(config?.online_payments_enabled)); });
    return () => { active = false; };
  }, [checkoutOpen]);

  async function payOnline() {
    setError(''); setNotice(''); setOnlineBusy(true);
    try {
      if (!(await loadRazorpayScript()) || !window.Razorpay) throw new ApiError('Razorpay Checkout could not be loaded. Check your connection or use bank transfer.');
      const provider = await createRazorpayOrder(order.order_id);
      const checkout = new window.Razorpay({
        key: provider.key_id, amount: provider.amount_paise, currency: provider.currency, name: provider.merchant_name,
        description: `Campaign ${order.order_id}`, order_id: provider.razorpay_order_id, prefill: provider.prefill,
        theme: { color: '#1e1b4b' },
        handler: async (response: RazorpayResponse) => {
          try {
            const updated = await verifyRazorpayPayment({ order_id: order.order_id, ...response });
            onUpdated(updated);
            setNotice(updated.outcome === 'settled' ? 'Payment received. Your booking is confirmed and the GST tax invoice is ready below.'
              : 'Payment received after the reservation window. Finance will confirm availability or refund you.');
          } catch (reason) { setError(reason instanceof Error ? reason.message : 'Payment verification failed. Do not pay again; contact support.'); }
          finally { setOnlineBusy(false); }
        },
        modal: { ondismiss: () => setOnlineBusy(false) },
      });
      checkout.on('payment.failed', response => { setError(`Payment failed: ${response.error?.description || 'the bank declined it'}. You can retry while the hold is active.`); setOnlineBusy(false); });
      checkout.open();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : reason instanceof Error ? reason.message : 'Online payment could not start.');
      setOnlineBusy(false);
    }
  }

  async function submitPayment() {
    if (!finalTotal) return;
    if (method === 'BANK_TRANSFER' && !reference.trim()) { setError('Add your bank transaction reference first.'); return; }
    setError(''); setNotice(''); setBusy(true);
    try {
      const updated = await submitCustomerCheckout(order.order_id, method, reference.trim() || undefined);
      onUpdated(updated);
      setNotice('Your payment details are now in the staff verification queue. The campaign is not booked yet.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : reason instanceof Error ? reason.message : 'Could not submit checkout.');
    } finally { setBusy(false); }
  }

  async function reserveHold() {
    setError(''); setNotice(''); setHoldBusy(true);
    try {
      const updated = await reserveCustomerHold(order.order_id);
      onUpdated(updated);
      setNotice('The live placements are held for 15 minutes. Complete checkout before the timer expires.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : reason instanceof Error ? reason.message : 'Could not reserve the placements.');
    } finally { setHoldBusy(false); }
  }

  return <article className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
    <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="font-extrabold">{order.order_id}</p><p className="mt-1 text-xs text-slate-500">{order.start_date} – {order.end_date} · {order.items.length} placement{order.items.length === 1 ? '' : 's'}</p></div><span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold">{order.status.replaceAll('_', ' ')}</span></div>
    <div className="mt-3 grid gap-2 sm:grid-cols-2">{order.items.map(item => <div key={item.asset_id} className="rounded-lg bg-slate-50 p-3"><p className="text-sm font-bold">{item.title}</p><p className="mt-1 text-xs text-slate-500">{item.area}, {item.city} · {item.asset_id}</p></div>)}</div>
    {order.status === 'REQUEST_RECEIVED' || order.status === 'IN_REVIEW' ? <p className="mt-3 flex items-start gap-2 rounded-xl bg-amber-50 p-3 text-xs leading-5 text-amber-950"><Clock3 className="mt-0.5 shrink-0" size={15} />{order.status === 'IN_REVIEW' ? 'The team is confirming placement dates and campaign terms. Checkout becomes available after a final quote is sent.' : 'Request received. The team must confirm dates and final pricing before checkout.'}</p> : null}
    {view !== 'bill' && order.status === 'QUOTATION_SENT' && finalTotal != null ? <section className="mt-4 rounded-xl border border-lime-300 bg-lime-50 p-4"><div className="flex items-start justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-wide text-slate-600">Confirmed quote · amount due</p><p className="mt-1 text-2xl font-extrabold text-slate-950">{money.format(finalTotal)}</p></div><ShieldCheck size={20} className="text-emerald-700" /></div><p className="mt-2 text-xs leading-5 text-slate-600">Review your itemized order and total. Reserve the media for 15 minutes, then choose cash or bank transfer. Staff verifies receipt before confirmation.</p>
      {order.hold_status !== 'ACTIVE' && order.hold_status !== 'CONFIRMED' ? <button type="button" disabled={holdBusy} onClick={() => void reserveHold()} className="mt-3 min-h-11 w-full rounded-lg bg-lime-300 px-4 text-sm font-extrabold text-slate-950 disabled:opacity-50">{holdBusy ? 'Checking availability…' : order.hold_status === 'EXPIRED' ? 'Reserve again for 15 minutes' : 'Reserve placements · 15 minute hold'}</button> : null}
      {order.hold_status === 'ACTIVE' ? <p className="mt-3 rounded-lg bg-white p-3 text-xs font-semibold text-emerald-900">Hold active until {formatServerTimeOfDay(order.hold_expires_at, 'expiry')}{order.booking_codes?.length ? ` · ${order.booking_codes.join(', ')}` : ''}.</p> : null}
      {order.hold_status === 'CONFIRMED' ? <p className="mt-3 rounded-lg bg-white p-3 text-xs font-semibold text-emerald-900">Confirmed booking{order.booking_codes?.length === 1 ? '' : 's'}: {order.booking_codes?.join(', ')}.</p> : null}
      {order.hold_status === 'ACTIVE' && order.payment_status !== 'PENDING_REVIEW' && order.payment_status !== 'VERIFIED' ? <>
      <div className="mt-4 grid gap-2 sm:grid-cols-2"><label className={`cursor-pointer rounded-lg border p-3 text-sm font-bold ${method === 'CASH' ? 'border-slate-900 bg-white' : 'border-slate-200'}`}><input type="radio" name={`payment-${order.order_id}`} checked={method === 'CASH'} onChange={() => setMethod('CASH')} className="mr-2 accent-lime-600" />Cash to DreamsAdverstings</label><label className={`cursor-pointer rounded-lg border p-3 text-sm font-bold ${method === 'BANK_TRANSFER' ? 'border-slate-900 bg-white' : 'border-slate-200'}`}><input type="radio" name={`payment-${order.order_id}`} checked={method === 'BANK_TRANSFER'} onChange={() => setMethod('BANK_TRANSFER')} className="mr-2 accent-lime-600" />Bank transfer</label></div>
      {method === 'BANK_TRANSFER' ? <label className="mt-3 block text-xs font-semibold text-slate-600">Bank transaction reference<input value={reference} onChange={event => setReference(event.target.value.slice(0, 128))} maxLength={128} autoComplete="off" className="mt-1 block min-h-10 w-full rounded-lg border border-slate-300 px-3 text-sm" placeholder="UTR / transaction reference" /></label> : <p className="mt-3 rounded-lg bg-white p-3 text-xs leading-5 text-slate-600">Select this after you have paid cash to the DreamsAdverstings team. Staff will confirm receipt before marking the bill paid.</p>}
      <button type="button" disabled={busy} onClick={() => void submitPayment()} className="mt-3 min-h-11 w-full rounded-lg bg-slate-950 px-4 text-sm font-bold text-white disabled:opacity-50">{busy ? 'Submitting…' : 'Submit payment for staff verification'}</button>
      {onlineEnabled ? <button type="button" disabled={onlineBusy} onClick={() => void payOnline()} className="mt-2 inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-lg border border-indigo-900 bg-white px-4 text-sm font-bold text-indigo-950 disabled:opacity-50"><CreditCard size={16} />{onlineBusy ? 'Opening secure checkout…' : 'Pay online now · card, UPI or netbanking'}</button> : null}
      </> : null}
      {order.hold_status !== 'ACTIVE' ? <p className="mt-3 text-xs text-slate-500">Checkout opens once the placements are held. The hold expires after 15 minutes if payment is not submitted.</p> : null}
      {error ? <p role="alert" className="mt-3 text-sm text-rose-700">{error}</p> : null}
    </section> : null}
    {view !== 'checkout' && order.payment_status === 'PENDING_REVIEW' ? <p className="mt-4 rounded-xl bg-amber-50 p-3 text-xs leading-5 text-amber-950"><Clock3 size={14} className="mr-1 inline" />{order.payment_method === 'RAZORPAY' ? (order.payment_review_note || 'Online payment received; finance is confirming availability.') : `${order.payment_method === 'CASH' ? 'Cash receipt' : 'Bank transfer'} pending staff verification${order.payment_reference ? ` · Reference ${order.payment_reference}` : ''}. The campaign is not confirmed yet.`}</p> : null}
    {view !== 'checkout' && order.payment_status === 'REJECTED' ? <p className="mt-4 rounded-xl bg-rose-50 p-3 text-xs leading-5 text-rose-900">Payment was not verified. {order.payment_review_note || 'Please check the reference with the team and submit again.'}</p> : null}
    {view !== 'checkout' && finalTotal != null ? <CustomerBill order={order} customer={customer} /> : null}
    {view !== 'checkout' && Array.isArray(order.invoices) && order.invoices.length ? <section className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50/60 p-4" aria-label="GST tax invoices"><p className="flex items-center gap-2 text-sm font-extrabold text-emerald-950"><FileText size={16} />GST tax invoice{order.invoices.length === 1 ? '' : 's'}</p><ul className="mt-2 grid gap-2">{order.invoices.map(invoice => <li key={invoice.invoice_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white p-3 text-xs"><span><strong className="block text-slate-900">{invoice.invoice_number}</strong><span className="text-slate-500">{invoice.placement} · {invoice.supply_type}</span></span><span className="flex items-center gap-3"><strong>{billMoney.format(invoice.total_amount_inr)}</strong><Link href={`/customer-portal/invoices/${invoice.invoice_id}`} className="rounded-lg border border-slate-300 px-3 py-1.5 font-bold text-indigo-900">View / print</Link></span></li>)}</ul></section> : null}
    {view !== 'checkout' && Array.isArray(order.refunds) && order.refunds.length ? <section className="mt-3 rounded-xl border border-sky-200 bg-sky-50/60 p-4" aria-label="Refunds"><p className="text-sm font-extrabold text-sky-950">Refunds</p><ul className="mt-2 grid gap-1 text-xs text-slate-700">{order.refunds.map(refund => <li key={refund.refund_id} className="flex flex-wrap justify-between gap-2"><span>{refund.status}{refund.credit_note_number ? ` · credit note ${refund.credit_note_number}` : ''} · {refund.reason}</span><strong>{billMoney.format(refund.amount_inr)}</strong></li>)}</ul></section> : null}
    {notice ? <p role="status" className="mt-3 rounded-lg bg-emerald-50 p-3 text-xs text-emerald-900">{notice}</p> : null}
    {order.status !== 'QUOTATION_SENT' && order.payment_status !== 'VERIFIED' ? <p className="mt-3 text-xs text-slate-500">Indicative request estimate: {money.format(order.total_inr)} · not a bill or payment due until the quote is confirmed.</p> : null}
  </article>;
}

function CustomerBill({ order, customer }: { order: CustomerOrder; customer?: CustomerProfile | null }) {
  const paid = order.payment_status === 'VERIFIED';
  const pricing = order.pricing || {};
  const amount = (key: string) => Number(pricing[key] ?? 0);
  const lines = Array.isArray(pricing.line_items) ? pricing.line_items as Array<{ asset_id: string; title: string; duration_months: number; monthly_rate: number; display_subtotal: number; installation_charge: number; printing_charge: number; line_total: number }> : [];
  const id = `customer-bill-${order.order_id}`;

  function printBill() {
    const bill = document.getElementById(id);
    if (!bill) return;
    bill.dataset.printing = 'true';
    const reset = () => { delete bill.dataset.printing; };
    window.addEventListener('afterprint', reset, { once: true });
    window.print();
    window.setTimeout(reset, 1500);
  }

  return <section id={id} className="customer-print-bill mt-4 overflow-hidden rounded-xl border border-slate-200 bg-white" aria-label={paid ? 'Payment receipt' : 'Campaign proforma bill'}>
    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 bg-slate-50 p-4 sm:p-5"><div><p className="text-[10px] font-extrabold uppercase tracking-[.18em] text-indigo-800">DreamsAdverstings · Pune</p><h3 className="mt-1 text-lg font-extrabold">{paid ? 'Payment receipt' : 'Campaign quote & bill'}</h3><p className="mt-1 text-xs text-slate-500">{paid ? 'Payment reconciled by staff' : 'Final quote · payable after you submit checkout'}</p></div><div className="text-left sm:text-right"><p className="text-[10px] font-bold uppercase tracking-wide text-slate-500">Reference</p><p className="mt-1 break-all text-xs font-bold">{order.order_id}</p><span className={`mt-2 inline-flex rounded-full px-2.5 py-1 text-[10px] font-extrabold ${paid ? 'bg-emerald-100 text-emerald-900' : order.payment_status === 'PENDING_REVIEW' ? 'bg-amber-100 text-amber-900' : 'bg-indigo-100 text-indigo-900'}`}>{paid ? 'PAID' : order.payment_status === 'PENDING_REVIEW' ? 'PAYMENT UNDER REVIEW' : 'READY FOR CHECKOUT'}</span></div></div>
    <div className="grid gap-3 p-4 text-xs sm:grid-cols-2 sm:p-5"><div><p className="font-bold text-slate-500">Billed to</p><p className="mt-1 font-bold text-slate-900">{customer?.full_name || 'Advertiser account'}</p><p className="text-slate-600">{customer?.company_name || ''}</p><p className="text-slate-600">{customer?.email || ''}</p></div><div className="sm:text-right"><p className="font-bold text-slate-500">Campaign period</p><p className="mt-1 font-semibold">{order.start_date} – {order.end_date}</p><p className="mt-1 text-slate-500">{order.items.length} selected placement{order.items.length === 1 ? '' : 's'}</p></div></div>
    <div className="px-4 sm:px-5"><div className="overflow-x-auto"><table className="w-full min-w-[520px] border-collapse text-left text-xs"><thead><tr className="border-y border-slate-200 text-[10px] uppercase tracking-wide text-slate-500"><th className="py-2 pr-3">Media placement</th><th className="py-2 px-2 text-right">Months</th><th className="py-2 px-2 text-right">Monthly rate</th><th className="py-2 pl-2 text-right">Media subtotal</th></tr></thead><tbody>{lines.length ? lines.map(line => <tr key={line.asset_id} className="border-b border-slate-100"><td className="py-3 pr-3"><strong className="block text-slate-900">{line.title}</strong><span className="text-[10px] text-slate-500">{line.asset_id}</span></td><td className="py-3 px-2 text-right">{line.duration_months}</td><td className="py-3 px-2 text-right">{billMoney.format(line.monthly_rate)}</td><td className="py-3 pl-2 text-right font-semibold">{billMoney.format(line.display_subtotal)}</td></tr>) : order.items.map(item => <tr key={item.asset_id} className="border-b border-slate-100"><td className="py-3 pr-3"><strong className="block">{item.title}</strong><span className="text-[10px] text-slate-500">{item.asset_id}</span></td><td className="py-3 px-2 text-right">—</td><td className="py-3 px-2 text-right">—</td><td className="py-3 pl-2 text-right">{billMoney.format(order.total_inr)}</td></tr>)}</tbody></table></div>
    <div className="ml-auto grid max-w-sm gap-1.5 py-4 text-xs"><BillRow label="Media subtotal" value={amount('subtotal_display')} /><BillRow label="Mounting / installation" value={amount('installation_total')} /><BillRow label="Printing & production" value={amount('printing_total') + amount('production_total')} /><BillRow label="Platform service fee" value={amount('platform_commission')} /><BillRow label="Taxable amount" value={amount('taxable_amount')} strong /><BillRow label="CGST" value={amount('cgst_amount')} /><BillRow label="SGST" value={amount('sgst_amount')} /><BillRow label="IGST" value={amount('igst_amount')} /><BillRow label="GST total" value={amount('gst_amount')} /><div className="mt-2 flex items-center justify-between border-t-2 border-slate-900 pt-3 text-base font-extrabold"><span>{paid ? 'Amount received' : 'Total payable'}</span><span>{billMoney.format(finalAmount(order))}</span></div></div>
    </div>
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50 p-4 sm:px-5"><p className="max-w-2xl text-[10px] leading-4 text-slate-500">{paid ? `Payment via ${order.payment_method === 'CASH' ? 'cash' : order.payment_method === 'RAZORPAY' ? 'Razorpay online payment' : 'bank transfer'}${order.payment_reference ? ` · reference ${order.payment_reference}` : ''}${order.payment_verified_at ? ` · verified ${formatServerDateTime(order.payment_verified_at)}` : ''}.` : 'Proforma bill only; final availability and payment are subject to staff confirmation. This is not a GST tax invoice.'} {paid ? 'GST tax invoices for each placement are listed below this receipt.' : ''}</p><button type="button" onClick={printBill} className="customer-print-hide inline-flex min-h-10 shrink-0 items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 text-xs font-bold text-slate-900"><Printer size={14}/>{paid ? 'Print receipt' : 'Download / print bill'}</button></div>
  </section>;
}

function finalAmount(order: CustomerOrder) { return order.final_total_inr ?? order.total_inr; }
function BillRow({ label, value, strong = false }: { label: string; value: number; strong?: boolean }) {
  return <div className={`flex justify-between gap-5 ${strong ? 'font-bold text-slate-900' : 'text-slate-600'}`}><span>{label}</span><span>{billMoney.format(value)}</span></div>;
}
