'use client';

import { useMemo, useState } from 'react';
import { Printer, ReceiptText } from 'lucide-react';
import type { VendorMediaAsset } from '../../lib/api-client';

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 });
const today = new Date().toISOString().slice(0, 10);

// Mirrors backend/app/services/pricing_engine.py:calculate_quotation_pricing so the vendor
// estimate reconciles with the server quote to the paisa. Vendors cannot call
// POST /pricing/estimate (customer/staff scope only), so the formula is kept in sync here.
const COMMISSION_RATE_PERCENT = 8; // settings.PLATFORM_COMMISSION_RATE — applied to media (display) value only
const GST_RATE_PERCENT = 18; // settings.GST_TAX_RATE — SAC 998366, sale of other advertising space
const COMPANY_STATE_CODE = '27'; // Maharashtra, gst_billing_service.company_config.state_code
const SUPPLY_STATES = [
  { code: '27', label: 'Maharashtra (27) · CGST + SGST' },
  { code: 'OTHER', label: 'Outside Maharashtra · IGST' },
] as const;

const toPaise = (rupees: number) => Math.round(Math.max(0, Number.isFinite(rupees) ? rupees : 0) * 100);
// Half-up rounding of (paise * percent / 100) using integers, matching Decimal ROUND_HALF_UP.
const percentOf = (paise: number, percent: number) => Math.floor((paise * percent + 50) / 100);
const rupees = (paise: number) => paise / 100;

function monthsBetween(from: string, to: string) {
  const days = Math.max(1, Math.ceil((new Date(to).getTime() - new Date(from).getTime()) / 86_400_000) + 1);
  return Math.max(1, Math.ceil(days / 30));
}

export function VendorBillingEstimate({ assets }: { assets: VendorMediaAsset[] }) {
  const [selected, setSelected] = useState<number[]>([]);
  const [start, setStart] = useState(today);
  const [end, setEnd] = useState(today);
  const [extra, setExtra] = useState('0');
  const [supplyState, setSupplyState] = useState<string>(COMPANY_STATE_CODE);
  const [estimateCode, setEstimateCode] = useState('');
  const eligible = assets.filter(asset => asset.verification_status === 'Approved');
  const months = monthsBetween(start, end);
  const estimate = useMemo(() => {
    const lines = eligible.filter(asset => selected.includes(asset.id)).map(asset => {
      const isLed = asset.format_type === 'LED';
      return {
        asset,
        media: toPaise(asset.monthly_rate_inr ?? 0) * months,
        // LED placements carry no flex installation or printing charge on the server quote.
        installation: isLed ? 0 : toPaise(asset.installation_charge_inr ?? 0),
        printing: isLed ? 0 : toPaise(asset.printing_charge_inr ?? 0),
      };
    });
    const media = lines.reduce((total, line) => total + line.media, 0);
    const installation = lines.reduce((total, line) => total + line.installation, 0);
    const printing = lines.reduce((total, line) => total + line.printing, 0);
    const services = toPaise(Number(extra) || 0);
    const commission = percentOf(media, COMMISSION_RATE_PERCENT);
    const taxable = media + installation + printing + services + commission;
    const gst = percentOf(taxable, GST_RATE_PERCENT);
    const intraState = supplyState === COMPANY_STATE_CODE;
    const cgst = intraState ? Math.floor((gst + 1) / 2) : 0;
    const sgst = intraState ? gst - cgst : 0;
    const igst = intraState ? 0 : gst;
    return { lines, media, installation, printing, services, commission, taxable, gst, cgst, sgst, igst, intraState, total: taxable + cgst + sgst + igst };
  }, [eligible, extra, months, selected, supplyState]);

  function toggle(id: number) {
    setSelected(current => current.includes(id) ? current.filter(item => item !== id) : [...current, id]);
    setEstimateCode('');
  }

  function printEstimate() {
    setEstimateCode(`EST-${new Date().toISOString().slice(0, 10).replaceAll('-', '')}-${crypto.randomUUID().slice(0, 6).toUpperCase()}`);
    window.setTimeout(() => window.print(), 100);
  }

  return <section id="billing-estimate" className="vendor-estimate rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
    <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-[.16em] text-lime-700">Vendor tools · estimate only</p><h2 className="mt-1 flex items-center gap-2 text-xl font-extrabold"><ReceiptText size={20} />Campaign billing estimate</h2><p className="mt-1 max-w-2xl text-sm leading-6 text-slate-500">Build a printable estimate from your approved media rates, service charges and GST. This is not a tax invoice or final customer quote.</p></div><button type="button" onClick={printEstimate} disabled={!estimate.lines.length || !start || !end || end < start} className="vendor-estimate-hide inline-flex min-h-10 items-center gap-2 rounded-lg bg-slate-950 px-4 text-sm font-bold text-white disabled:opacity-40"><Printer size={15} />Print / Save PDF</button></div>
    <div className="vendor-estimate-hide mt-4 grid gap-3 md:grid-cols-4"><label className="text-xs font-bold text-slate-600">Campaign starts<input type="date" value={start} min={today} onChange={event => { setStart(event.target.value); setEstimateCode(''); }} className="mt-1 block min-h-10 w-full rounded-lg border border-slate-300 px-3 text-sm text-slate-900" /></label><label className="text-xs font-bold text-slate-600">Campaign ends<input type="date" value={end} min={start || today} onChange={event => { setEnd(event.target.value); setEstimateCode(''); }} className="mt-1 block min-h-10 w-full rounded-lg border border-slate-300 px-3 text-sm text-slate-900" /></label><label className="text-xs font-bold text-slate-600">Additional services (₹)<input type="number" min="0" step="100" value={extra} onChange={event => { setExtra(event.target.value); setEstimateCode(''); }} className="mt-1 block min-h-10 w-full rounded-lg border border-slate-300 px-3 text-sm text-slate-900" /></label><label className="text-xs font-bold text-slate-600">Customer place of supply<select value={supplyState} onChange={event => { setSupplyState(event.target.value); setEstimateCode(''); }} className="mt-1 block min-h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900">{SUPPLY_STATES.map(state => <option key={state.code} value={state.code}>{state.label}</option>)}</select></label></div>
    <div className="vendor-estimate-hide mt-4 grid gap-2 sm:grid-cols-2">{eligible.length ? eligible.map(asset => <label key={asset.id} className="flex cursor-pointer items-center gap-3 rounded-xl border border-slate-200 p-3 hover:border-lime-500"><input type="checkbox" checked={selected.includes(asset.id)} onChange={() => toggle(asset.id)} className="h-4 w-4 accent-lime-600" /><span className="min-w-0 flex-1"><strong className="block truncate text-sm">{asset.title}</strong><span className="text-xs text-slate-500">{asset.asset_code} · {asset.area ?? 'Pune'} · {inr.format(asset.monthly_rate_inr ?? 0)} / month</span></span></label>) : <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600 sm:col-span-2">No approved vendor media to estimate. Submitted or sample inventory is excluded.</p>}</div>
    {estimate.lines.length ? <div className="mt-4 grid gap-5 lg:grid-cols-[1fr_.8fr]"><div className="rounded-xl border border-slate-200 p-4"><h3 className="font-bold">Estimate line items · {months} billable month{months === 1 ? '' : 's'}</h3><div className="mt-3 divide-y divide-slate-100">{estimate.lines.map(line => <div key={line.asset.id} className="flex justify-between gap-4 py-2 text-sm"><span>{line.asset.title}<small className="block text-xs text-slate-500">Media {inr.format(rupees(line.media))} · install {inr.format(rupees(line.installation))} · print {inr.format(rupees(line.printing))}</small></span><strong>{inr.format(rupees(line.media + line.installation + line.printing))}</strong></div>)}</div></div><div className="vendor-estimate-summary rounded-xl bg-slate-950 p-4 text-white"><p className="text-sm font-bold">Estimated bill breakdown</p><dl className="mt-3 space-y-2 text-sm"><div className="flex justify-between"><dt>Media</dt><dd>{inr.format(rupees(estimate.media))}</dd></div><div className="flex justify-between"><dt>Installation</dt><dd>{inr.format(rupees(estimate.installation))}</dd></div><div className="flex justify-between"><dt>Printing</dt><dd>{inr.format(rupees(estimate.printing))}</dd></div><div className="flex justify-between"><dt>Additional services</dt><dd>{inr.format(rupees(estimate.services))}</dd></div><div className="flex justify-between"><dt>Platform commission ({COMMISSION_RATE_PERCENT}% of media)</dt><dd>{inr.format(rupees(estimate.commission))}</dd></div><div className="flex justify-between border-t border-white/20 pt-2"><dt>Taxable amount · SAC 998366</dt><dd>{inr.format(rupees(estimate.taxable))}</dd></div>{estimate.intraState ? <><div className="flex justify-between"><dt>CGST ({GST_RATE_PERCENT / 2}%)</dt><dd>{inr.format(rupees(estimate.cgst))}</dd></div><div className="flex justify-between"><dt>SGST ({GST_RATE_PERCENT / 2}%)</dt><dd>{inr.format(rupees(estimate.sgst))}</dd></div></> : <div className="flex justify-between"><dt>IGST ({GST_RATE_PERCENT}%)</dt><dd>{inr.format(rupees(estimate.igst))}</dd></div>}<div className="flex justify-between border-t border-lime-300 pt-3 text-base font-extrabold text-lime-300"><dt>Estimated total</dt><dd>{inr.format(rupees(estimate.total))}</dd></div></dl>{estimateCode ? <p className="mt-3 text-xs text-slate-300">{estimateCode} · {start} to {end} · {estimate.intraState ? 'Intra-State (CGST+SGST)' : 'Inter-State (IGST)'}</p> : null}</div></div> : <p className="vendor-estimate-hide mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">Select one or more approved placements to prepare an estimate.</p>}
    <p className="vendor-estimate-hide mt-3 text-xs leading-5 text-slate-500">Indicative calculator using current listing rates and the same commission, GST and place-of-supply rules as the server quote. Date availability, discounts, production scope and vendor settlement must be confirmed by staff before sale.</p>
  </section>;
}
