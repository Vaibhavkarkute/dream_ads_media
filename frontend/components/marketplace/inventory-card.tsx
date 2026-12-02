'use client';

import { useState } from 'react';
import { MapPin, QrCode } from 'lucide-react';
import type { MediaAsset } from '../../types/marketplace';

const money = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });
const illustrativeImages = [
  { src: '/images/marketplace/pune-hoarding-deccan.jpg', label: 'Illustrative Pune roadside hoarding' },
  { src: '/images/marketplace/pune-hoarding-kothrud.jpg', label: 'Illustrative outdoor billboard on a Pune street' },
  { src: '/images/marketplace/pune-led-hoarding.jpg', label: 'Illustrative digital billboard in Pune' },
];

function imageForAsset(asset: MediaAsset) {
  // Stable per listing, so a card does not change image on every re-render.
  const key = `${asset.id}:${asset.sr_no}:${asset.title}`;
  const hash = Array.from(key).reduce((value, char) => ((value * 31) + char.charCodeAt(0)) >>> 0, 7);
  return illustrativeImages[hash % illustrativeImages.length];
}

interface InventoryCardProps {
  asset: MediaAsset;
  selected?: boolean;
  selectionLimitReached?: boolean;
  onToggleSelection?: (asset: MediaAsset) => void;
}


export function InventoryCard({ asset, selected = false, selectionLimitReached = false, onToggleSelection }: InventoryCardProps) {
  const illustrativeImage = imageForAsset(asset);
  const [enquiryOpen, setEnquiryOpen] = useState(false);
  const [enquiryMessage, setEnquiryMessage] = useState('');
  const [enquiryError, setEnquiryError] = useState('');
  const [qrOpen, setQrOpen] = useState(false);
  const scanUrl = typeof window === 'undefined' ? '' : `${window.location.origin}/scan/${encodeURIComponent(asset.id)}`;
  async function submitEnquiry(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setEnquiryMessage(''); setEnquiryError('');
    const form = new FormData(event.currentTarget);
    const dates = { start_date: String(form.get('start_date') || ''), end_date: String(form.get('end_date') || '') };
    try {
      const response = await fetch('/api/backend/enquiries', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ asset_code: asset.id, contact_name: form.get('contact_name'), contact_email: form.get('contact_email'), contact_phone: form.get('contact_phone'), company_name: form.get('company_name'), message: form.get('message'), start_date: dates.start_date || null, end_date: dates.end_date || null }) });
      const data = await response.json(); if (!response.ok) throw new Error(data.detail || 'Enquiry could not be sent.');
      setEnquiryMessage(`Enquiry ${data.enquiry_code} sent. ${data.estimate_total_inr ? `Indicative estimate: ₹${new Intl.NumberFormat('en-IN').format(data.estimate_total_inr)}.` : ''}`); setEnquiryOpen(false);
    } catch (error) { setEnquiryError(error instanceof Error ? error.message : 'Enquiry could not be sent.'); }
  }
  const availabilityLabel = asset.is_demo_data
    ? 'Illustrative · enquiry only'
    : asset.is_immediate ? 'Available now' : 'Check dates';
  const trustLabel = asset.is_demo_data ? 'Demo listing' : asset.vendor_verified ? 'Verified' : 'Listed';

  return (
    <article className={`group flex h-full min-h-[470px] flex-col overflow-hidden rounded-2xl border bg-white text-slate-900 shadow-[0_8px_30px_rgba(14,29,23,.10)] transition duration-300 hover:-translate-y-1 hover:shadow-[0_18px_48px_rgba(14,29,23,.18)] ${selected ? 'border-lime-400 ring-2 ring-lime-300/60' : 'border-slate-200'}`}>
      <div className="relative h-52 shrink-0 overflow-hidden bg-gradient-to-br from-emerald-950 via-slate-700 to-amber-700 sm:h-56">
        <img
          src={asset.image_url || illustrativeImage.src}
          alt={asset.image_url ? `Photo of ${asset.title}` : `${illustrativeImage.label}; not a photo of this specific placement`}
          loading="lazy"
          decoding="async"
          className="absolute inset-0 h-full w-full object-cover transition duration-500 group-hover:scale-105"
          onError={(event) => { event.currentTarget.style.display = 'none'; }}
        />
        <div className="absolute inset-0 bg-gradient-to-t from-black/75 via-black/15 to-black/10" />
        <span className="absolute left-3 top-3 rounded-full border border-white/20 bg-slate-950/75 px-3 py-1.5 text-[11px] font-bold uppercase tracking-wide text-white backdrop-blur">{asset.format_code} · {asset.media_category}</span>
        <span className={`absolute right-3 top-3 rounded-full px-3 py-1.5 text-[11px] font-bold shadow-sm ${asset.is_immediate && !asset.is_demo_data ? 'bg-lime-300 text-slate-950' : 'bg-white text-slate-800'}`}>{availabilityLabel}</span>
        <span className="absolute bottom-3 left-3 flex items-center gap-1.5 text-sm font-bold text-white"><MapPin size={15} className="text-lime-300" />{asset.area}, {asset.city}</span>
        <span className="absolute bottom-3 right-3 rounded-md border border-white/15 bg-black/65 px-2.5 py-1.5 text-[10px] font-bold text-white">{asset.image_url ? 'Media owner photo' : 'Illustrative image'}</span>
      </div>

      <div className="flex flex-1 flex-col p-5">
        <div className="flex min-h-[58px] items-start justify-between gap-3">
          <h3 className="line-clamp-2 text-lg font-bold leading-snug text-slate-950">{asset.title}</h3>
          <span className={`shrink-0 rounded-full px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide ${asset.is_demo_data ? 'bg-amber-100 text-amber-900' : 'bg-emerald-100 text-emerald-900'}`}>{trustLabel}</span>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-3 rounded-xl bg-slate-50 px-3.5 py-4">
          <div><p className="text-[11px] font-semibold uppercase tracking-wide text-slate-600">Display size</p><p className="mt-1.5 text-base font-bold text-slate-950">{asset.width_ft} × {asset.height_ft} ft</p></div>
          <div><p className="text-[11px] font-semibold uppercase tracking-wide text-slate-600">Monthly media rate</p><p className="mt-1.5 text-lg font-extrabold leading-tight text-slate-950">{money.format(asset.display_cost_pm)}</p></div>
        </div>

        <p className="mt-3 text-xs leading-relaxed text-slate-600">Indicative rate. Printing, installation, taxes and final availability are confirmed in your quote.</p>
        {onToggleSelection ? !asset.is_demo_data ? <button
            type="button"
            aria-pressed={selected}
            disabled={!selected && selectionLimitReached}
            onClick={() => onToggleSelection(asset)}
            className={`mt-auto flex min-h-12 w-full items-center justify-between rounded-lg px-4 text-left text-sm font-bold transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-lime-500 disabled:cursor-not-allowed disabled:opacity-50 ${selected ? 'bg-lime-300 text-slate-950' : 'bg-slate-950 text-white hover:bg-lime-300 hover:text-slate-950'}`}
          >
            {selected ? 'Added to campaign' : selectionLimitReached ? 'Limit of 50 reached' : 'Select for campaign'} <span aria-hidden="true">{selected ? '✓' : '+'}</span>
          </button> : <p className="mt-auto rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-semibold leading-5 text-amber-950">Sample listing: ask about this area, but it cannot be reserved or checked out.</p> : null}
        <button type="button" onClick={() => setEnquiryOpen(!enquiryOpen)} className="mt-2 flex min-h-11 items-center justify-between rounded-lg border border-slate-300 px-4 text-sm font-bold text-slate-800 transition hover:border-slate-950 hover:bg-slate-50 hover:text-slate-950">Ask about availability <span aria-hidden="true">↗</span></button>
        <a href={`/scan/${encodeURIComponent(asset.id)}`} className="mt-2 inline-flex items-center justify-center gap-2 text-xs font-bold text-indigo-800"><QrCode size={15}/>Scan-to-book QR <span className="sr-only">for {asset.title}</span></a><button type="button" onClick={() => setQrOpen(!qrOpen)} aria-expanded={qrOpen} className="mt-2 inline-flex items-center justify-center gap-2 text-xs font-bold text-indigo-800"><QrCode size={15}/>{qrOpen ? 'Hide QR code' : 'Show scan QR'}</button>{qrOpen && <div className="mt-2 rounded-xl bg-slate-50 p-2 text-center"><img src={`https://api.qrserver.com/v1/create-qr-code/?size=150x150&data=${encodeURIComponent(scanUrl)}`} alt={`QR code to check ${asset.title}`} className="mx-auto h-32 w-32"/><p className="mt-1 text-[10px] text-slate-500">Scan for live availability and booking request</p></div>}
        {enquiryMessage && <p role="status" className="mt-2 rounded-lg bg-emerald-50 p-3 text-xs text-emerald-900">{enquiryMessage}</p>}
        {enquiryError && <p role="alert" className="mt-2 rounded-lg bg-rose-50 p-3 text-xs text-rose-800">{enquiryError}</p>}
        {enquiryOpen && <form onSubmit={submitEnquiry} className="mt-3 grid gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3"><input name="contact_name" required minLength={2} maxLength={255} placeholder="Your name" className="rounded-lg border border-slate-300 px-3 py-2 text-sm"/><input name="contact_email" type="email" required placeholder="Email" className="rounded-lg border border-slate-300 px-3 py-2 text-sm"/><input name="contact_phone" type="tel" required minLength={8} maxLength={32} placeholder="Phone" className="rounded-lg border border-slate-300 px-3 py-2 text-sm"/><input name="company_name" placeholder="Company (optional)" className="rounded-lg border border-slate-300 px-3 py-2 text-sm"/><div className="grid grid-cols-2 gap-2"><input name="start_date" aria-label="Campaign start date" type="date" className="rounded-lg border border-slate-300 px-2 py-2 text-xs"/><input name="end_date" aria-label="Campaign end date" type="date" className="rounded-lg border border-slate-300 px-2 py-2 text-xs"/></div><textarea name="message" placeholder="Campaign details (optional)" maxLength={4000} className="rounded-lg border border-slate-300 px-3 py-2 text-sm"/><button className="rounded-lg bg-slate-950 px-3 py-2.5 text-xs font-bold text-white">Send enquiry to media team</button></form>}
      </div>
    </article>
  );
}
