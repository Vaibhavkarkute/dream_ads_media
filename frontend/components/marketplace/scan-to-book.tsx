'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { ArrowLeft, CalendarDays, MapPin, QrCode } from 'lucide-react';

type ScanResult = { id: string; title: string; area: string; city: string; width_ft: number; height_ft: number; display_cost_pm: number; booking_status: string; available_from: string; can_request_booking: boolean; booking_note: string; is_demo_data?: boolean };
const money = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });
export function ScanToBook({ assetCode }: { assetCode: string }) {
  const [asset, setAsset] = useState<ScanResult | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    fetch(`/api/backend/qr/${encodeURIComponent(assetCode)}`, { cache: 'no-store', signal: controller.signal })
      .then(async response => { const payload = await response.json(); if (!response.ok) throw new Error(payload.detail || 'This QR code is not available.'); return payload as ScanResult; })
      .then(setAsset).catch(cause => { if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : 'Could not check this placement.'); });
    return () => controller.abort();
  }, [assetCode]);
  const checkoutPath = `/customer-portal/estimate-tool?asset_id=${encodeURIComponent(assetCode)}`;
  const signInPath = `/auth/signin?portal=customer&from=${encodeURIComponent(checkoutPath)}`;
  const qrImage = `https://api.qrserver.com/v1/create-qr-code/?size=220x220&data=${encodeURIComponent(typeof window === 'undefined' ? '' : `${window.location.origin}/scan/${assetCode}`)}`;
  return <main className="min-h-screen bg-slate-100 px-4 py-10 text-slate-900"><div className="mx-auto max-w-3xl"><Link href="/" className="inline-flex items-center gap-2 text-sm font-bold text-slate-600"><ArrowLeft size={16}/>Marketplace</Link><section className="mt-5 overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-xl"><div className="bg-slate-950 p-6 text-white sm:p-8"><p className="flex items-center gap-2 text-xs font-bold uppercase tracking-[.2em] text-lime-300"><QrCode size={16}/>Scan-to-book placement</p><h1 className="mt-3 text-3xl font-extrabold">Check this banner</h1><p className="mt-2 text-sm text-slate-300">Booking records are checked. Sample inventory status is indicative and dates need media-owner confirmation.</p></div>{error ? <div role="alert" className="p-6 text-sm text-rose-800">{error}</div> : !asset ? <p className="p-6 text-sm text-slate-500">Checking placement and booking dates…</p> : <div className="grid gap-6 p-6 sm:grid-cols-[1fr_240px] sm:p-8"><div><span className={`rounded-full px-3 py-1.5 text-xs font-extrabold ${asset.is_demo_data ? 'bg-amber-100 text-amber-950' : asset.can_request_booking ? 'bg-emerald-100 text-emerald-900' : 'bg-rose-100 text-rose-900'}`}>{asset.booking_status}</span><h2 className="mt-4 text-2xl font-extrabold">{asset.title}</h2><p className="mt-2 flex items-center gap-1.5 text-sm text-slate-500"><MapPin size={15}/>{asset.area}, {asset.city} · {asset.width_ft} × {asset.height_ft} ft</p><p className="mt-5 text-xs font-bold uppercase text-slate-500">Indicative monthly rate</p><p className="mt-1 text-3xl font-black">{money.format(asset.display_cost_pm)}</p><p className="mt-2 text-xs leading-5 text-slate-500">{asset.can_request_booking ? 'You can request these dates. Availability and the final price require media-owner confirmation.' : `Currently booked. Check again after ${asset.available_from}.`}</p>{asset.is_demo_data && <p className="mt-3 rounded-lg bg-amber-50 p-3 text-xs text-amber-900">Demo listing: this is illustrative sample data and not a confirmed real location.</p>}<Link href={asset.can_request_booking ? signInPath : '/#inventory'} className="mt-5 inline-flex min-h-12 items-center gap-2 rounded-xl bg-slate-950 px-5 text-sm font-bold text-white">{asset.can_request_booking ? 'Sign in to continue to estimate' : 'Browse other placements'}<CalendarDays size={16}/></Link><p className="mt-2 text-[11px] text-slate-500">Sign-in is required before a booking request. Nothing is purchased automatically.</p></div><div className="rounded-2xl bg-slate-50 p-4 text-center"><img src={qrImage} alt={`QR code for ${asset.title}`} className="mx-auto h-[180px] w-[180px] rounded-lg bg-white p-2"/><p className="mt-2 text-xs font-bold text-slate-700">Share this placement QR</p><p className="mt-1 break-all text-[10px] text-slate-500">{assetCode}</p></div></div>}</section></div></main>;
}
