'use client';

import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { X } from 'lucide-react';
import { ApiError, createCampaignOrder, type CampaignOrderResponse } from '../../lib/api-client';
import type { MediaAsset } from '../../types/marketplace';

interface CampaignOrderDrawerProps {
  assets: MediaAsset[];
  onClose: () => void;
  onRemove: (assetId: string) => void;
  onOrderCreated: (orderId: string, total: number) => void;
}

interface CampaignDraft {
  startDate?: string;
  endDate?: string;
  slots?: Record<string, number>;
}

const DRAFT_STORAGE_KEY = 'dreams-campaign-order-draft-v1';
const money = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });

function dateValue(date: Date) {
  return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, '0'), String(date.getDate()).padStart(2, '0')].join('-');
}

function defaultDates() {
  const start = new Date();
  start.setDate(start.getDate() + 7);
  const end = new Date(start);
  end.setDate(end.getDate() + 30);
  return { start: dateValue(start), end: dateValue(end) };
}

function readDraft(): CampaignDraft {
  try {
    const value: unknown = JSON.parse(window.sessionStorage.getItem(DRAFT_STORAGE_KEY) ?? 'null');
    if (!value || typeof value !== 'object') return {};
    const draft = value as CampaignDraft;
    return {
      startDate: typeof draft.startDate === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(draft.startDate) ? draft.startDate : undefined,
      endDate: typeof draft.endDate === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(draft.endDate) ? draft.endDate : undefined,
      slots: draft.slots && typeof draft.slots === 'object'
        ? Object.fromEntries(Object.entries(draft.slots).filter(([, value]) => typeof value === 'number' && Number.isInteger(value) && value >= 1 && value <= 12))
        : undefined,
    };
  } catch {
    return {};
  }
}

function isCampaignOrderResponse(order: CampaignOrderResponse['order'] | undefined) {
  return Boolean(order && typeof order.order_id === 'string' && typeof order.status === 'string');
}

export function CampaignOrderDrawer({ assets, onClose, onRemove, onOrderCreated }: CampaignOrderDrawerProps) {
  const defaults = useMemo(defaultDates, []);
  const dialogRef = useRef<HTMLElement>(null);
  const onCloseRef = useRef(onClose);
  const idempotencyKey = useRef<string | null>(null);
  const busyRef = useRef(false);
  onCloseRef.current = onClose;
  const [startDate, setStartDate] = useState(defaults.start);
  const [endDate, setEndDate] = useState(defaults.end);
  const [slots, setSlots] = useState<Record<string, number>>({});
  const [draftReady, setDraftReady] = useState(false);
  const [busy, setBusy] = useState(false);
  busyRef.current = busy;
  const [error, setError] = useState('');
  const [order, setOrder] = useState<CampaignOrderResponse['order'] | null>(null);
  const minStartDate = dateValue(new Date());
  const formReady = Boolean(startDate && endDate && endDate >= startDate && assets.length > 0);

  useEffect(() => {
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    dialogRef.current?.focus();
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault();
        if (!busyRef.current) onCloseRef.current();
      }
      if (event.key !== 'Tab' || !dialogRef.current) return;
      const focusable = Array.from(dialogRef.current.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
      )).filter((element) => element.getAttribute('aria-hidden') !== 'true');
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.body.style.overflow = previousOverflow;
      previousFocus?.focus();
    };
  }, []);

  useEffect(() => {
    idempotencyKey.current = null;
    setError('');
  }, [assets]);

  useEffect(() => {
    const draft = readDraft();
    if (draft.startDate) setStartDate(draft.startDate);
    if (draft.endDate) setEndDate(draft.endDate);
    if (draft.slots) setSlots(draft.slots);
    setDraftReady(true);
  }, []);

  useEffect(() => {
    if (!draftReady) return;
    try {
      window.sessionStorage.setItem(DRAFT_STORAGE_KEY, JSON.stringify({ startDate, endDate, slots }));
    } catch {
      // A browser with storage disabled can still submit the current draft.
    }
  }, [startDate, endDate, slots, draftReady]);

  function changeDraft(change: () => void) {
    if (order) return;
    change();
    idempotencyKey.current = null;
    setError('');
  }

  async function submitOrder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!formReady || order || busy) return;
    setBusy(true);
    setError('');
    const key = idempotencyKey.current ?? (typeof crypto.randomUUID === 'function' ? crypto.randomUUID().replaceAll('-', '') : `${Date.now()}-${Math.random().toString(36).slice(2)}`);
    idempotencyKey.current = key;
    try {
      const result = await createCampaignOrder({
        items: assets.map((asset) => ({ asset_id: asset.id, slots_requested: slots[asset.id] ?? 1 })),
        start_date: startDate,
        end_date: endDate,
        idempotency_key: key,
      });
      if (!isCampaignOrderResponse(result.order)) throw new Error('The campaign request did not include an order reference.');
      try { window.sessionStorage.removeItem(DRAFT_STORAGE_KEY); } catch { /* The order is saved even if browser storage is unavailable. */ }
      setOrder(result.order);
      onOrderCreated(result.order.order_id, result.pricing.grand_total);
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        window.location.assign('/auth/signin?portal=customer&from=%2Fcustomer-portal%3Fview%3Drequests');
        return;
      }
      setError(reason instanceof Error ? reason.message : 'We could not submit this campaign request. Please retry.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-[80] flex items-end justify-center bg-black/60 p-0 backdrop-blur-sm sm:items-center sm:p-5" onMouseDown={(event) => { if (!busy && event.target === event.currentTarget) onClose(); }}>
      <section ref={dialogRef} tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="campaign-order-title" className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-t-3xl border border-white/15 bg-[#161c18] p-5 text-white shadow-2xl outline-none sm:rounded-3xl sm:p-7">
        <header className="flex items-start justify-between gap-4">
          <div>
            <p className="text-[10px] font-bold uppercase tracking-[.2em] text-lime-300">Campaign shortlist · {assets.length} placement{assets.length === 1 ? '' : 's'}</p>
            <h2 id="campaign-order-title" className="mt-2 text-2xl font-bold">Plan your campaign request</h2>
            <p className="mt-2 max-w-xl text-sm leading-6 text-white/65">Set dates and review the estimate. We’ll save one request for the whole shortlist; the team must confirm availability and final pricing.</p>
          </div>
          <button type="button" onClick={onClose} disabled={busy} aria-label="Close campaign shortlist" className="rounded-full p-2 text-white/65 transition hover:bg-white/10 hover:text-white disabled:opacity-40"><X size={19} /></button>
        </header>

        <form onSubmit={submitOrder}>
          <div className="mt-6 grid gap-3 sm:grid-cols-2">
            <label className="text-xs font-semibold text-white/75">Campaign starts
              <input type="date" min={minStartDate} value={startDate} disabled={Boolean(order)} onChange={(event) => changeDraft(() => setStartDate(event.target.value))} className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-3 text-sm text-white outline-none focus:border-lime-300 disabled:opacity-60" required />
            </label>
            <label className="text-xs font-semibold text-white/75">Campaign ends
              <input type="date" min={startDate || minStartDate} value={endDate} disabled={Boolean(order)} onChange={(event) => changeDraft(() => setEndDate(event.target.value))} className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/5 px-3 py-3 text-sm text-white outline-none focus:border-lime-300 disabled:opacity-60" required />
            </label>
          </div>
          {!formReady ? <p role="alert" className="mt-3 text-xs text-rose-300">Choose an end date on or after the start date.</p> : null}

          <ul className="mt-6 space-y-3">
            {assets.map((asset) => {
              const isLed = asset.is_digital || asset.format_code === 'LED';
              return (
                <li key={asset.id} className="rounded-2xl border border-white/10 bg-white/[.035] p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold leading-5 text-white">{asset.title}</p>
                      <p className="mt-1 text-xs text-white/55">{asset.area}, {asset.city} · {asset.format_label}</p>
                      <p className="mt-1 text-xs text-white/60">Indicative media rate {money.format(asset.display_cost_pm)} / month{isLed ? ` · ${slots[asset.id] ?? 1} LED slot${(slots[asset.id] ?? 1) === 1 ? '' : 's'}` : ''}</p>
                    </div>
                    <button type="button" disabled={Boolean(order)} onClick={() => onRemove(asset.id)} className="px-2 py-1 text-xs font-semibold text-white/50 hover:text-white disabled:opacity-40">Remove</button>
                  </div>
                  {isLed ? <label className="mt-3 inline-flex items-center gap-2 text-[11px] font-semibold text-white/65">LED slots
                    <input type="number" min={1} max={12} value={slots[asset.id] ?? 1} disabled={Boolean(order)} onChange={(event) => changeDraft(() => setSlots((current) => ({ ...current, [asset.id]: Math.min(12, Math.max(1, Number(event.target.value) || 1)) })))} className="w-20 rounded-lg border border-white/15 bg-white/5 px-2 py-1.5 text-sm text-white disabled:opacity-60" />
                  </label> : null}
                </li>
              );
            })}
          </ul>

          {error ? <p role="alert" className="mt-5 rounded-xl border border-rose-300/25 bg-rose-400/10 px-4 py-3 text-sm leading-5 text-rose-100">{error}</p> : null}
          {order ? <div role="status" className="mt-5 rounded-xl border border-lime-300/25 bg-lime-300/10 px-4 py-4 text-sm leading-6 text-lime-100"><p className="font-bold">Request {order.order_id} saved</p><p>{order.message}</p><p className="mt-1">Server estimate: {money.format(order.total_inr)}. This is a request only; no inventory was reserved and no payment was taken.</p></div> : null}

          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-white/10 pt-5">
            <p className="max-w-sm text-[11px] leading-5 text-white/45">Rates shown on cards are indicative. The server recalculates your estimate from the current listing data.</p>
            <button type="submit" disabled={!formReady || busy || Boolean(order)} className="min-h-11 rounded-xl bg-lime-300 px-5 py-3 text-xs font-bold text-slate-950 transition hover:bg-lime-200 disabled:cursor-not-allowed disabled:opacity-50">
              {busy ? 'Saving request…' : order ? 'Request received' : 'Submit campaign request'}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
