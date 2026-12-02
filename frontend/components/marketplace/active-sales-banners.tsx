'use client';

import { useEffect, useState } from 'react';

type Banner = { id: number; title: string; location: string; image_url: string; target_url: string | null; placement: string };

export function ActiveSalesBanners({ placement = 'homepage', compact = false }: { placement?: string; compact?: boolean }) {
  const [banners, setBanners] = useState<Banner[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    fetch(`/api/backend/banners/active?placement=${encodeURIComponent(placement)}`, { cache: 'no-store', signal: controller.signal })
      .then(response => response.ok ? response.json() as Promise<Banner[]> : [])
      .then(items => { if (!controller.signal.aborted && Array.isArray(items)) setBanners(items); })
      .catch(() => undefined);
    return () => controller.abort();
  }, [placement]);
  if (!banners.length) return null;
  return <section aria-label="Featured sales campaigns" className={`mx-auto grid w-full max-w-7xl gap-3 px-4 sm:px-6 ${compact ? 'my-4 sm:grid-cols-2 lg:grid-cols-3' : 'my-8 sm:grid-cols-2 lg:grid-cols-3'}`}>
    {banners.map(banner => <a key={banner.id} href={banner.target_url || '#inventory'} target={banner.target_url ? '_blank' : undefined} rel={banner.target_url ? 'noreferrer' : undefined} className={`group relative isolate overflow-hidden rounded-2xl bg-slate-950 text-white ${compact ? 'h-36' : 'h-48'}`}>
      <img src={banner.image_url} alt="" loading="lazy" className="absolute inset-0 -z-20 h-full w-full object-cover transition duration-500 group-hover:scale-105" />
      <div className="absolute inset-0 -z-10 bg-gradient-to-r from-slate-950/90 via-slate-950/55 to-slate-950/5" />
      <span className="absolute left-4 top-4 rounded-full bg-lime-300 px-2.5 py-1 text-[10px] font-extrabold uppercase tracking-wide text-slate-950">Featured in {banner.location}</span>
      <div className="absolute inset-x-4 bottom-4"><p className="text-lg font-extrabold leading-tight">{banner.title}</p><p className="mt-1 text-xs text-white/75">Explore the campaign placement ↗</p></div>
    </a>)}
  </section>;
}
