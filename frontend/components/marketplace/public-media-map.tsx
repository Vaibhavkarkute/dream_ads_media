'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { ArrowUpRight, MapPin, RefreshCw } from 'lucide-react';
import type { MediaAsset } from '../../types/marketplace';

type MapStatus = { total_listed: number; available_now: number; sold_out_now: number; held_now?: number; upcoming_bookings: number; expired: number | null; live_database_inventory_present?: boolean; demo_inventory_count?: number; live_inventory_count?: number; note: string };

export function PublicMediaMap() {
  const [items, setItems] = useState<MediaAsset[]>([]);
  const [status, setStatus] = useState<MapStatus | null>(null);
  const [selected, setSelected] = useState('');
  const [areaFilter, setAreaFilter] = useState('All Pune');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function load(signal?: AbortSignal) {
    setLoading(true); setError('');
    try {
      const [inventory, counts] = await Promise.all([
        fetch('/api/backend/inventory?limit=100&offset=0', { cache: 'no-store', signal }).then(async response => { if (!response.ok) throw new Error('Marketplace inventory could not be loaded.'); return response.json(); }),
        fetch('/api/backend/map/status', { cache: 'no-store', signal }).then(async response => response.ok ? response.json() as Promise<MapStatus> : null),
      ]);
      const firstPage = inventory as { total: number; items: MediaAsset[] };
      let all = [...firstPage.items];
      for (let offset = 100; offset < Math.min(firstPage.total, 500); offset += 100) {
        const response = await fetch(`/api/backend/inventory?limit=100&offset=${offset}`, { cache: 'no-store', signal });
        if (!response.ok) break;
        const page = await response.json() as { items: MediaAsset[] };
        all = all.concat(page.items);
      }
      if (!signal?.aborted) { setItems(all); setStatus(counts); setSelected(current => current || all[0]?.id || ''); }
    } catch (cause) { if (!signal?.aborted) setError(cause instanceof Error ? cause.message : 'Map data could not be loaded.'); }
    finally { if (!signal?.aborted) setLoading(false); }
  }

  useEffect(() => { const controller = new AbortController(); void load(controller.signal); return () => controller.abort(); }, []);
  const areas = useMemo(() => ['All Pune', ...Array.from(new Set(items.map(item => item.area))).sort()], [items]);
  const visible = useMemo(() => items.filter(item => areaFilter === 'All Pune' || item.area === areaFilter), [items, areaFilter]);
  const active = visible.find(item => item.id === selected) ?? visible[0];
  const mapUrl = active ? `https://www.openstreetmap.org/export/embed.html?bbox=${active.lng - .012},${active.lat - .012},${active.lng + .012},${active.lat + .012}&layer=mapnik&marker=${active.lat},${active.lng}` : '';

  return <section id="map" className="section section--paper scroll-mt-20">
    <div className="section-heading"><div><p className="eyebrow">Explore the city</p><h2>Pune media,<br /><span>mapped for you.</span></h2></div><p className="section-heading__copy">Browse listed locations, see which listings are illustrative, and open a placement’s same-site scan page to start a campaign request.</p></div>
    <div className="overflow-hidden rounded-[1.5rem] border border-black/10 bg-white shadow-[0_16px_40px_rgba(15,23,42,.08)]"><div className="grid lg:grid-cols-[.9fr_1.1fr]">
      <div className="p-5 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-3"><div><p className="text-xs font-bold uppercase tracking-wide text-lime-700">Inventory overview</p><h3 className="mt-1 text-xl font-extrabold">{status?.total_listed ?? items.length} listed placements</h3></div><button type="button" onClick={() => void load()} disabled={loading} aria-label="Refresh map inventory" className="rounded-full border border-slate-200 p-2 hover:bg-slate-50 disabled:opacity-50"><RefreshCw size={15} className={loading?'animate-spin':''}/></button></div>
        <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-5">{[['Live available', status?.available_now ?? 0],['Booked now',status?.sold_out_now??0],['On hold',status?.held_now??0],['Upcoming',status?.upcoming_bookings??0],['Sample listings',status?.demo_inventory_count??0]].map(([label,value])=><div key={String(label)} className="rounded-xl bg-[#f4f3ed] p-3"><span className="block text-[10px] font-semibold text-slate-500">{label}</span><strong className="mt-1 block text-lg">{String(value)}</strong></div>)}</div>
        <label className="mt-4 block text-xs font-bold text-slate-600">Pune corridor<select value={areaFilter} onChange={event=>setAreaFilter(event.target.value)} className="mt-1 block min-h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900">{areas.map(area=><option key={area}>{area}</option>)}</select></label>
        {error?<p role="alert" className="mt-3 rounded-lg bg-rose-50 p-3 text-xs text-rose-800">{error}</p>:null}
        <div className="mt-4 max-h-[25rem] space-y-2 overflow-y-auto pr-1">{visible.map(item=><button key={item.id} type="button" onClick={()=>setSelected(item.id)} className={`w-full rounded-xl border p-3 text-left transition ${active?.id===item.id?'border-lime-500 bg-lime-50':'border-slate-200 hover:border-slate-400'}`}><span className="flex items-start justify-between gap-2"><strong className="text-sm leading-5">{item.title}</strong><span className={`shrink-0 rounded-full px-2 py-1 text-[9px] font-bold uppercase ${item.is_demo_data?'bg-amber-100 text-amber-900':'bg-emerald-100 text-emerald-900'}`}>{item.is_demo_data?'Sample':'Live'}</span></span><span className="mt-1 block text-xs text-slate-500">{item.area} · {item.format_code} · {item.width_ft} × {item.height_ft} ft</span><span className="mt-1 flex items-center gap-1 text-[11px] font-semibold text-slate-600"><MapPin size={12}/>{item.is_demo_data?'Indicative · confirm dates':item.is_immediate?'Available now':'Check campaign dates'}</span></button>)}</div>
      </div>
      {active?<div className="flex min-h-[32rem] flex-col border-t border-slate-200 bg-[#f7f6f1] lg:border-l lg:border-t-0"><div className="flex items-start justify-between gap-3 p-4"><div><p className="text-[10px] font-bold uppercase tracking-wide text-lime-700">Selected media placement</p><h3 className="mt-1 font-extrabold">{active.title}</h3><p className="mt-1 text-xs text-slate-500">{active.area}, {active.city} · {active.lat.toFixed(5)}, {active.lng.toFixed(5)}</p></div><span className="rounded-full bg-white px-3 py-1 text-[10px] font-bold">{active.is_demo_data?'Illustrative listing':'Verified listing'}</span></div><iframe title={`Pune map location for ${active.title}`} src={mapUrl} className="min-h-[25rem] w-full flex-1 border-0" loading="lazy"/><div className="flex flex-wrap items-center justify-between gap-3 bg-white p-4"><p className="max-w-md text-xs leading-5 text-slate-500">{active.is_demo_data?'This sample listing cannot reserve media. Staff must confirm a verified placement and dates.':'Availability is rechecked when you reserve a 15-minute hold.'}</p><Link href={`/scan/${encodeURIComponent(active.id)}`} className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-[#171a14] px-4 text-xs font-bold text-white">Check & request booking <ArrowUpRight size={14}/></Link></div></div>:<div className="grid min-h-[32rem] place-items-center border-t border-slate-200 bg-[#f7f6f1] text-sm text-slate-500 lg:border-l lg:border-t-0">{loading?'Loading location map…':'No map locations in this corridor.'}</div>}
    </div><p className="border-t border-slate-200 px-5 py-3 text-[10px] leading-4 text-slate-500">{status?.note ?? 'Location data is provided by inventory records. Sample listings are illustrative and not confirmed placements.'} Map tiles © OpenStreetMap contributors.</p></div>
  </section>;
}
