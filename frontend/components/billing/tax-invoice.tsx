'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { ArrowLeft, Printer } from 'lucide-react';
import { ApiError, getCustomerInvoice, type InvoiceDetail } from '../../lib/api-client';
import { formatServerDate } from '../../lib/server-time';

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 2, maximumFractionDigits: 2 });

const ONES = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve', 'Thirteen',
  'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen'];
const TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety'];

function belowThousand(value: number): string {
  const hundreds = Math.floor(value / 100);
  const rest = value % 100;
  const words = hundreds ? `${ONES[hundreds]} Hundred` : '';
  const tail = rest < 20 ? ONES[rest] : `${TENS[Math.floor(rest / 10)]}${rest % 10 ? ` ${ONES[rest % 10]}` : ''}`;
  return [words, tail].filter(Boolean).join(' ');
}

/** Indian numbering (lakh/crore) amount in words, as printed on GST invoices. */
export function rupeesInWords(amount: number): string {
  const totalPaise = Math.round(amount * 100);  // whole paise first, so 0.995 cannot become "100 paise"
  const paise = totalPaise % 100;
  let rupees = Math.floor(totalPaise / 100);
  if (rupees === 0 && paise === 0) return 'Zero Rupees Only';
  const parts: string[] = [];
  const crore = Math.floor(rupees / 10000000); rupees %= 10000000;
  const lakh = Math.floor(rupees / 100000); rupees %= 100000;
  const thousand = Math.floor(rupees / 1000); rupees %= 1000;
  if (crore) parts.push(`${belowThousand(crore)} Crore`);
  if (lakh) parts.push(`${belowThousand(lakh)} Lakh`);
  if (thousand) parts.push(`${belowThousand(thousand)} Thousand`);
  if (rupees) parts.push(belowThousand(rupees));
  const words = parts.join(' ');
  return `${words ? `${words} Rupees` : ''}${paise ? `${words ? ' and ' : ''}${belowThousand(paise)} Paise` : ''} Only`;
}

export function TaxInvoice({ invoiceId }: { invoiceId: number }) {
  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    getCustomerInvoice(invoiceId, controller.signal).then(setInvoice).catch(reason => {
      if (controller.signal.aborted) return;
      setError(reason instanceof ApiError && reason.status === 404 ? 'This invoice was not found for your account.' : reason instanceof Error ? reason.message : 'Invoice could not be loaded.');
    });
    return () => controller.abort();
  }, [invoiceId]);

  function print() {
    const node = document.getElementById('tax-invoice');
    if (!node) return;
    node.dataset.printing = 'true';
    const reset = () => { delete node.dataset.printing; };
    window.addEventListener('afterprint', reset, { once: true });
    window.print();
    window.setTimeout(reset, 1500);
  }

  const interState = invoice ? invoice.igst_amount_inr > 0 : false;
  return <main className="min-h-screen bg-slate-100 px-4 py-7 text-slate-900 sm:px-8"><div className="mx-auto max-w-4xl">
    <div className="customer-print-hide mb-4 flex flex-wrap items-center justify-between gap-3">
      <Link href="/customer-portal?view=billing" className="inline-flex items-center gap-2 text-sm font-bold text-indigo-900"><ArrowLeft size={16} />Back to billing</Link>
      {invoice ? <button type="button" onClick={print} className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-slate-950 px-4 text-sm font-bold text-white"><Printer size={15} />Print / save as PDF</button> : null}
    </div>
    {error ? <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</p> : null}
    {!invoice && !error ? <p role="status" className="rounded-xl bg-white p-5 text-sm text-slate-500">Loading tax invoice…</p> : null}
    {invoice ? <section id="tax-invoice" className="customer-print-bill overflow-hidden rounded-2xl border border-slate-300 bg-white" aria-label={`Tax invoice ${invoice.invoice_number}`}>
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-300 p-6">
        <div><p className="text-[10px] font-extrabold uppercase tracking-[.18em] text-indigo-800">{invoice.document_type}</p>
          <h1 className="mt-1 text-xl font-extrabold">{invoice.supplier.legal_name}</h1>
          <p className="text-xs text-slate-600">{invoice.supplier.address}</p>
          <p className="mt-1 text-xs font-semibold">GSTIN: {invoice.supplier.gstin ?? 'Not configured'} · State {invoice.supplier.state ?? invoice.supplier.state_code}</p></div>
        <dl className="grid grid-cols-[auto_auto] gap-x-4 gap-y-1 text-xs">
          <dt className="text-slate-500">Invoice no.</dt><dd className="font-extrabold">{invoice.invoice_number}</dd>
          <dt className="text-slate-500">Date</dt><dd>{formatServerDate(invoice.issued_at, '—')}</dd>
          <dt className="text-slate-500">Financial year</dt><dd>{invoice.financial_year ?? '—'}</dd>
          <dt className="text-slate-500">Place of supply</dt><dd>{invoice.place_of_supply ?? invoice.place_of_supply_state_code ?? invoice.supplier.state_code}</dd>
          <dt className="text-slate-500">Reverse charge</dt><dd>{invoice.reverse_charge ? 'Yes' : 'No'}</dd>
        </dl>
      </header>
      <div className="grid gap-4 border-b border-slate-200 p-6 text-xs sm:grid-cols-2">
        <div><p className="font-bold text-slate-500">Billed to</p><p className="mt-1 text-sm font-bold">{invoice.recipient.name}</p>
          {invoice.recipient.billing_address ? <p className="text-slate-600">{invoice.recipient.billing_address}</p> : null}
          <p className="text-slate-600">{invoice.recipient.email}</p>
          {invoice.recipient.state ? <p className="text-slate-600">State: {invoice.recipient.state}</p> : null}
          <p className="mt-1 font-semibold">GSTIN: {invoice.recipient.gstin ?? 'Unregistered'}</p></div>
        <div className="sm:text-right"><p className="font-bold text-slate-500">Campaign</p><p className="mt-1 font-semibold">{invoice.campaign_order_id}</p>
          <p className="text-slate-600">Booking {invoice.booking_code}</p>
          {invoice.period ? <p className="text-slate-600">{invoice.period.start} – {invoice.period.end}</p> : null}</div>
      </div>
      <div className="overflow-x-auto px-6"><table className="w-full min-w-[560px] border-collapse text-left text-xs"><thead><tr className="border-b border-slate-300 text-[10px] uppercase tracking-wide text-slate-500"><th className="py-2 pr-3">Description</th><th className="py-2 px-2">SAC</th><th className="py-2 pl-2 text-right">Taxable value</th></tr></thead>
        <tbody><tr className="border-b border-slate-100"><td className="py-3 pr-3"><strong className="block">{invoice.description}</strong><span className="text-slate-500">{invoice.placement} · {invoice.asset_code}</span></td><td className="py-3 px-2">{invoice.sac_code}</td><td className="py-3 pl-2 text-right font-semibold">{inr.format(invoice.taxable_amount_inr)}</td></tr></tbody></table></div>
      <div className="ml-auto grid max-w-sm gap-1.5 px-6 py-4 text-xs">
        <Row label="Taxable value" value={invoice.taxable_amount_inr} strong />
        {interState ? <Row label="IGST @ 18%" value={invoice.igst_amount_inr} /> : <><Row label="CGST @ 9%" value={invoice.cgst_amount_inr} /><Row label="SGST @ 9%" value={invoice.sgst_amount_inr} /></>}
        <div className="mt-2 flex items-center justify-between border-t-2 border-slate-900 pt-3 text-base font-extrabold"><span>Invoice total</span><span>{inr.format(invoice.total_amount_inr)}</span></div>
        <p className="text-[11px] text-slate-600">{rupeesInWords(invoice.total_amount_inr)}</p>
      </div>
      <footer className="border-t border-slate-200 bg-slate-50 p-6 text-[11px] leading-5 text-slate-600">
        <p>{invoice.supply_type} · Payment status: {invoice.payment_status}. This is a computer-generated tax invoice.</p>
        {invoice.notes ? <p className="mt-1 font-semibold text-amber-800">{invoice.notes}</p> : null}
      </footer>
    </section> : null}
  </div></main>;
}

function Row({ label, value, strong = false }: { label: string; value: number; strong?: boolean }) {
  return <div className={`flex justify-between gap-5 ${strong ? 'font-bold text-slate-900' : 'text-slate-600'}`}><span>{label}</span><span>{inr.format(value)}</span></div>;
}
