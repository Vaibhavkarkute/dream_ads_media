'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { ArrowLeft, Calculator, LoaderCircle, Printer, RotateCcw } from 'lucide-react';
import { ApiError, calculatePricing, createCampaignOrder, getInventory, type PricingResponse } from '../../lib/api-client';
import type { MediaAsset } from '../../types/marketplace';

const money = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });

export function EstimateTool() {
  const [inventory, setInventory] = useState<MediaAsset[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [duration, setDuration] = useState(1);
  const [quote, setQuote] = useState<PricingResponse | null>(null);
  const [loadingItems, setLoadingItems] = useState(true);
  const [calculating, setCalculating] = useState(false);
  const [error, setError] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [submittingOrder, setSubmittingOrder] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    getInventory({ limit: 100 }, controller.signal)
      .then((result) => { setInventory(result.items); const assetId = new URLSearchParams(window.location.search).get('asset_id'); if (assetId && result.items.some(item => item.id === assetId)) setSelected([assetId]); })
      .catch((reason: unknown) => {
        if (reason instanceof DOMException && reason.name === 'AbortError') return;
        setError(reason instanceof ApiError && reason.status === 401
          ? 'Sign in to view current placements and calculate an estimate.'
          : reason instanceof Error ? reason.message : 'Could not load placements.');
      })
      .finally(() => { if (!controller.signal.aborted) setLoadingItems(false); });
    return () => controller.abort();
  }, []);

  const selectedAssets = useMemo(() => inventory.filter((item) => selected.includes(item.id)), [inventory, selected]);

  async function submitOrderRequest() {
    if (!startDate || !endDate || !selectedAssets.length) { setError('Choose placements and both campaign dates before continuing.'); return; }
    setError(''); setSubmittingOrder(true);
    try {
      const result = await createCampaignOrder({ items: selectedAssets.map(asset => ({ asset_id: asset.id, slots_requested: 1 })), start_date: startDate, end_date: endDate, idempotency_key: crypto.randomUUID() });
      window.location.assign(`/customer-portal?view=requests&order_id=${encodeURIComponent(result.order.order_id)}`);
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'The booking request could not be saved.'); }
    finally { setSubmittingOrder(false); }
  }

  async function calculate() {
    setError(''); setQuote(null); setCalculating(true);
    try {
      const result = await calculatePricing(selectedAssets.map((asset) => ({ asset_id: asset.id, duration_months: duration })));
      setQuote(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to calculate estimate.');
    } finally { setCalculating(false); }
  }

  return (
    <main className="min-h-screen bg-slate-100 px-4 py-8 text-slate-900 sm:px-8">
      <div className="mx-auto max-w-5xl">
        <Link href="/customer-portal" className="inline-flex items-center gap-2 text-sm font-semibold text-slate-600 hover:text-slate-950"><ArrowLeft size={16} />Back to workspace</Link>
        <header className="mt-6 rounded-3xl bg-slate-950 px-6 py-8 text-white sm:px-9">
          <p className="text-xs font-bold uppercase tracking-[.18em] text-amber-300">Campaign planning</p>
          <h1 className="mt-3 text-3xl font-bold sm:text-4xl">Build an estimate</h1>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-300">Select approved placements and a campaign duration. The server calculates indicative media, production and GST amounts from current listing rates.</p>
        </header>

        <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_360px]">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-7">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div><h2 className="text-lg font-bold">Choose placements</h2><p className="mt-1 text-sm text-slate-500">Select one or more media assets.</p></div>
              <label className="text-sm font-semibold">Duration
                <span className="mt-1 flex items-center gap-2"><input aria-label="Campaign duration in months" type="number" min={1} max={36} value={duration} onChange={(event) => setDuration(Math.min(36, Math.max(1, Number(event.target.value) || 1)))} className="w-20 rounded-lg border border-slate-300 px-3 py-2" /><span className="font-normal text-slate-500">months</span></span>
              </label>
            </div>
            {loadingItems ? <div className="mt-8 flex items-center gap-2 text-sm text-slate-500"><LoaderCircle className="animate-spin" size={16} />Loading marketplace inventory…</div> : null}
            {!loadingItems && !inventory.length && !error ? <p className="mt-6 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No approved placements are available right now.</p> : null}
            <div className="mt-5 grid gap-3 sm:grid-cols-2">
              {inventory.map((asset) => <label key={asset.id} className={`flex cursor-pointer gap-3 rounded-xl border p-4 transition ${selected.includes(asset.id) ? 'border-amber-500 bg-amber-50' : 'border-slate-200 hover:border-slate-400'}`}>
                <input type="checkbox" checked={selected.includes(asset.id)} onChange={(event) => { setQuote(null); setSelected((current) => event.target.checked ? [...current, asset.id] : current.filter((id) => id !== asset.id)); }} className="mt-1 accent-amber-500" />
                <span className="min-w-0"><span className="block truncate text-sm font-bold">{asset.title}</span><span className="mt-1 block text-xs text-slate-500">{asset.area} · {asset.format_label}</span><span className="mt-2 block text-sm font-semibold">{money.format(asset.display_cost_pm)} <span className="text-xs font-normal text-slate-500">/ month</span></span>{asset.is_demo_data ? <span className="mt-2 inline-block rounded bg-slate-100 px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-slate-500">Demo listing</span> : null}</span>
              </label>)}
            </div>
            <button disabled={!selected.length || loadingItems || calculating} onClick={calculate} className="mt-6 inline-flex min-h-11 items-center gap-2 rounded-xl bg-amber-400 px-5 py-3 text-sm font-bold text-slate-950 hover:bg-amber-300 disabled:cursor-not-allowed disabled:opacity-50"><Calculator size={17} />{calculating ? 'Calculating…' : 'Calculate estimate'}</button>
            {error ? <p role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p> : null}
          </section>

          <aside className="h-fit rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
            <div className="flex items-center justify-between"><h2 className="font-bold">Estimate summary</h2>{quote ? <button aria-label="Clear estimate" onClick={() => { setQuote(null); setSelected([]); }} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"><RotateCcw size={16} /></button> : null}</div>
            {!quote ? <p className="mt-3 text-sm leading-6 text-slate-500">Choose placements and calculate to see server-priced line items, taxes and the total.</p> : <>
              <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs font-bold uppercase tracking-wide text-amber-900">Indicative estimate · INR</p>
              <div className="mt-4 space-y-3">{quote.line_items.map((line) => <div key={line.asset_id} className="border-b border-slate-100 pb-3"><p className="text-sm font-semibold">{line.title}</p><p className="mt-1 text-xs text-slate-500">{line.monthly_rate > 0 ? `${line.duration_months} month${line.duration_months === 1 ? '' : 's'} · ` : ''}{line.format_code}</p><div className="mt-2 flex justify-between text-sm"><span>Amount</span><span>{money.format(line.line_total)}</span></div></div>)}</div>
              <dl className="mt-4 space-y-2 text-sm"><div className="flex justify-between"><dt className="text-slate-500">Media subtotal</dt><dd>{money.format(quote.subtotal_display)}</dd></div><div className="flex justify-between"><dt className="text-slate-500">Installation & printing</dt><dd>{money.format(quote.installation_total + quote.printing_total)}</dd></div><div className="flex justify-between"><dt className="text-slate-500">Platform commission</dt><dd>{money.format(quote.platform_commission)}</dd></div><div className="flex justify-between"><dt className="text-slate-500">{quote.supply_type}</dt><dd>{money.format(quote.gst_amount)}</dd></div><div className="flex justify-between text-xs"><dt className="text-slate-500">{quote.supply_type.startsWith('Intra-State') ? `CGST ${money.format(quote.cgst_amount)} + SGST ${money.format(quote.sgst_amount)}` : `IGST ${money.format(quote.igst_amount)}`}</dt><dd>Place of supply {quote.place_of_supply_state_code}</dd></div></dl>
              <div className="mt-4 flex justify-between border-t border-slate-200 pt-4 text-lg font-extrabold"><span>Estimated total</span><span>{money.format(quote.grand_total)}</span></div>
              <button onClick={() => window.print()} className="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-xl border border-slate-300 px-4 py-3 text-sm font-bold hover:bg-slate-50"><Printer size={16} />Print estimate</button><div className="mt-4 grid grid-cols-2 gap-2"><label className="text-xs font-semibold text-slate-600">Campaign starts<input type="date" value={startDate} onChange={e => setStartDate(e.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 px-2 py-2" /></label><label className="text-xs font-semibold text-slate-600">Campaign ends<input type="date" value={endDate} onChange={e => setEndDate(e.target.value)} className="mt-1 block w-full rounded-lg border border-slate-300 px-2 py-2" /></label></div><button disabled={submittingOrder || !selectedAssets.length} onClick={() => void submitOrderRequest()} className="mt-3 w-full rounded-xl bg-indigo-950 px-4 py-3 text-sm font-bold text-white disabled:opacity-50">{submittingOrder ? 'Saving request…' : 'Submit request & open workspace'}</button>
              <p className="mt-4 text-xs leading-5 text-slate-500">This is not a tax invoice, payment receipt or availability confirmation. Final pricing and inventory require DreamsAdverstings team review.</p>
            </>}
          </aside>
        </div>
      </div>
    </main>
  );
}
