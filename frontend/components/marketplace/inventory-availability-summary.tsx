'use client';

import { useEffect, useState } from 'react';

type Counts = { total_listed: number; available_now: number; sold_out_now: number; upcoming_bookings: number; expired: number | null; note: string; live_database_inventory_present?: boolean };
export function InventoryAvailabilitySummary() {
  const [counts, setCounts] = useState<Counts | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/backend/map/status', { cache: 'no-store', signal: controller.signal })
      .then(async response => response.ok ? response.json() as Promise<Counts> : null)
      .then(result => { if (!controller.signal.aborted && result) setCounts(result); }).catch(() => undefined);
    return () => controller.abort();
  }, []);
  if (!counts) return null;
  const demoOnly = !counts.live_database_inventory_present;
  const cards = [['Listed', counts.total_listed], [demoOnly ? 'Indicative open today' : 'Available today', counts.available_now], [demoOnly ? 'Sample sold out' : 'Sold out today', counts.sold_out_now], [demoOnly ? 'Sample future dates' : 'Upcoming campaigns', counts.upcoming_bookings], ['Permit expired', counts.expired == null ? 'Not tracked' : counts.expired]];
  return <section className="mb-5 rounded-2xl border border-white/15 bg-slate-950/65 p-4 text-white" aria-label="Map inventory status"><div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="text-sm font-extrabold">Pune map · availability overview</h3><p className="mt-1 text-[11px] text-slate-400">{demoOnly ? 'Sample inventory signals only; ask the media owner to confirm campaign dates.' : 'Availability is checked against connected records and confirmed again for your dates.'}</p></div><span className="rounded-full bg-white/10 px-3 py-1 text-[10px] font-bold text-white/70">{demoOnly ? 'Illustrative snapshot' : 'Connected snapshot'}</span></div><div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-5">{cards.map(([label, value]) => <div key={String(label)} className="rounded-xl bg-white/5 p-3"><p className="text-[10px] font-semibold text-slate-400">{label}</p><p className="mt-1 text-lg font-extrabold text-lime-200">{value}</p></div>)}</div><p className="mt-2 text-[10px] leading-4 text-amber-100/70">{counts.note}</p></section>;
}
