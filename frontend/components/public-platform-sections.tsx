'use client';

import { FormEvent, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { ArrowRight, ArrowUpRight, QrCode, Star } from 'lucide-react';

type MapPinItem = {
  asset_id: string;
  title: string;
  area: string;
  format_code: string;
  lat: number;
  lng: number;
  live_status: string;
  map_pin_color: 'green' | 'orange' | 'red' | 'gray';
  display_cost_pm: number;
  is_demo_data?: boolean;
};

type MapSnapshot = {
  counts: Record<'green' | 'orange' | 'red' | 'gray', number>;
  total_filtered: number;
  pins: MapPinItem[];
  date_check_notice?: string;
};

type PublicReview = {
  id: string;
  customer_name: string;
  asset_title: string;
  area: string;
  rating: number;
  title: string;
  comment: string;
  verified_completed_order: boolean;
};

type ReviewSnapshot = {
  total_verified_reviews: number;
  average_rating: number;
  google_maps_hq_review_url: string;
  reviews: PublicReview[];
};

const services = [
  'Outdoor hoardings', 'Unipole advertising', 'Digital LED screens', 'DOOH advertising',
  'Metro advertising', 'Bus advertising', 'Railway advertising', 'Airport advertising',
  'Mall advertising', 'Cinema advertising', 'Corporate advertising', 'Residential advertising',
  'Auto and cab branding', 'Experiential marketing', 'Brand activations', 'Creative and digital marketing',
];

const pinColors: Record<MapPinItem['map_pin_color'], string> = {
  green: '#3d8d68', orange: '#d89532', red: '#c75c50', gray: '#87908a',
};

function PuneAvailabilityMap({ snapshot }: { snapshot: MapSnapshot | null }) {
  const bounds = { west: 73.72, east: 74.00, south: 18.40, north: 18.68 };
  const pins = useMemo(() => (snapshot?.pins ?? []).filter(pin =>
    Number.isFinite(pin.lat) && Number.isFinite(pin.lng) && pin.lng >= bounds.west && pin.lng <= bounds.east && pin.lat >= bounds.south && pin.lat <= bounds.north
  ).map(pin => {
    const mercator = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI / 180) / 2));
    const y = (mercator(bounds.north) - mercator(pin.lat)) / (mercator(bounds.north) - mercator(bounds.south));
    return { ...pin, x: ((pin.lng - bounds.west) / (bounds.east - bounds.west)) * 100, y: y * 100 };
  }), [snapshot]);
  const mapUrl = `https://www.openstreetmap.org/export/embed.html?bbox=${bounds.west},${bounds.south},${bounds.east},${bounds.north}&layer=mapnik`;

  return (
    <div className="overflow-hidden rounded-3xl border border-[#dedbd1] bg-[#eeece5]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#dedbd1] px-5 py-4">
        <div><p className="text-xs font-bold uppercase tracking-[.15em] text-[#77796f]">Pune placements</p><p className="mt-1 text-sm font-semibold text-[#272b25]">Real street map · availability pins</p></div>
        <Link href="/#inventory" className="text-xs font-bold text-[#273a30] hover:underline">Browse inventory <ArrowUpRight size={14} className="inline" /></Link>
      </div>
      <div className="relative h-[min(65vw,560px)] min-h-[340px] bg-[#dfe8df]">
        <iframe title="OpenStreetMap showing Pune advertising placement locations" src={mapUrl} className="absolute inset-0 h-full w-full border-0" loading="lazy" referrerPolicy="no-referrer" />
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" role="group" aria-label="Pune media placements plotted by recorded latitude and longitude" className="absolute inset-0 h-full w-full">
          {pins.map(pin => <a key={pin.asset_id} href={`/scan/${encodeURIComponent(pin.asset_id)}`} aria-label={`${pin.title}, ${pin.area}; ${pin.live_status}`}>
            <circle cx={pin.x} cy={pin.y} r="1.7" fill={pinColors[pin.map_pin_color] || pinColors.gray} fillOpacity=".28" vectorEffect="non-scaling-stroke" stroke={pin.is_demo_data ? '#713f12' : 'white'} strokeWidth="2" strokeDasharray={pin.is_demo_data ? '3 2' : undefined} />
            <circle cx={pin.x} cy={pin.y} r=".78" fill={pinColors[pin.map_pin_color] || pinColors.gray} vectorEffect="non-scaling-stroke" stroke="white" strokeWidth="1.5" />
            <title>{pin.is_demo_data ? 'Illustrative sample · ' : 'Verified inventory · '}{pin.area}: {pin.title} · {pin.live_status} · {pin.lat.toFixed(5)}, {pin.lng.toFixed(5)}</title>
          </a>)}
        </svg>
        {!snapshot && <div className="absolute inset-0 grid place-items-center bg-[#e5ebe1]/80 text-sm text-[#35453a]">Loading live placement coordinates…</div>}
        {snapshot && !pins.length && <div className="absolute inset-0 grid place-items-center bg-white/75 text-sm text-[#35453a]">No inventory coordinates fall within the Pune map bounds.</div>}
        <span className="absolute left-3 top-3 rounded-lg bg-white/90 px-3 py-2 text-[10px] font-bold text-slate-700 shadow">Pune, Maharashtra · GPS coordinate view</span>
      </div>
      <div className="grid grid-cols-2 gap-px bg-[#dedbd1] sm:grid-cols-4">
        {(['green', 'orange', 'red', 'gray'] as const).map((color, index) => {
          const label = ['Available now', 'Expiring soon', 'Booked / running', 'Check dates'][index];
          return <div key={color} className="bg-white px-4 py-3"><p className="flex items-center gap-2 text-[11px] font-semibold text-[#6d7068]"><span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: pinColors[color] }} />{label}</p><p className="mt-1 text-lg font-bold text-[#272b25]">{snapshot?.counts[color] ?? '—'}</p></div>;
        })}
      </div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-[#dedbd1] bg-white px-5 py-3 text-[10px] font-semibold text-[#555b53]">
        {(['green', 'orange', 'red', 'gray'] as const).map((color, index) => <span key={color} className="inline-flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: pinColors[color] }} />{['Available', 'Expiring soon', 'Booked / running', 'Check dates'][index]}</span>)}
        <span className="inline-flex items-center gap-2"><i className="h-3 w-3 rounded-full border-2 border-dashed border-amber-900" />Illustrative sample location</span>
      </div>
      <p className="px-5 py-3 text-[11px] leading-5 text-[#77796f]">Verified listing pins use the media owner’s recorded latitude and longitude. Dashed amber rings mark illustrative sample records and are not an exact site location. Select a pin to open that placement. Map tiles © OpenStreetMap contributors.</p>
    </div>
  );
}

export function PublicServiceCatalog() {
  return <section id="services" className="section section--paper scroll-mt-24">
    <div className="section-heading">
      <div><p className="eyebrow">Full-spectrum media planning</p><h2>Sixteen ways<br />to <span>show up.</span></h2></div>
      <p className="section-heading__copy">Explore the media categories in our service catalogue. Instant marketplace listings currently focus on Pune outdoor placements and DOOH; other categories are enquiry-led.</p>
    </div>
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {services.map((service, index) => <a href="#contact" key={service} className="group flex min-h-28 flex-col justify-between rounded-2xl border border-[#dedbd1] bg-white p-5 transition hover:-translate-y-0.5 hover:border-[#9ca98e] hover:shadow-lg">
        <span className="text-[10px] font-bold tracking-[.15em] text-[#999a90]">{String(index + 1).padStart(2, '0')}</span>
        <span className="mt-4 flex items-center justify-between gap-2 text-sm font-semibold text-[#282c27]">{service}<ArrowUpRight size={15} className="shrink-0 text-[#76856d] transition group-hover:translate-x-0.5" /></span>
      </a>)}
    </div>
    <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-[#e8e6de] p-5">
      <p className="max-w-3xl text-xs leading-5 text-[#65685f]">Only listings shown in the marketplace have sample dimensions and indicative rates. Service cards do not imply confirmed inventory or a current booking price.</p>
      <a href="#inventory" className="text-xs font-bold text-[#273a30]">See listed media <ArrowRight size={14} className="inline" /></a>
    </div>
  </section>;
}

export function PublicPlatformSections() {
  const [mapSnapshot, setMapSnapshot] = useState<MapSnapshot | null>(null);
  const [reviews, setReviews] = useState<ReviewSnapshot | null>(null);
  const [reviewsLoaded, setReviewsLoaded] = useState(false);
  const [assetCode, setAssetCode] = useState('');
  const [qrError, setQrError] = useState('');
  const [contactBusy, setContactBusy] = useState(false);
  const [contactError, setContactError] = useState('');
  const [contactNotice, setContactNotice] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      fetch('/api/backend/map/pins', { cache: 'no-store', signal: controller.signal }).then(response => response.ok ? response.json() as Promise<MapSnapshot> : null),
      fetch('/api/backend/reviews', { cache: 'no-store', signal: controller.signal }).then(response => response.ok ? response.json() as Promise<ReviewSnapshot> : null),
    ]).then(([map, reviewData]) => {
      if (controller.signal.aborted) return;
      if (map) setMapSnapshot(map);
      if (reviewData) setReviews(reviewData);
      setReviewsLoaded(true);
    }).catch(() => { if (!controller.signal.aborted) setReviewsLoaded(true); });
    return () => controller.abort();
  }, []);

  function openQrPlacement(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = assetCode.trim();
    if (!code) { setQrError('Enter a placement code from a QR plaque or marketplace card.'); return; }
    if (!/^[A-Za-z0-9:_-]{3,180}$/.test(code)) { setQrError('That code contains unsupported characters. Check it and try again.'); return; }
    window.location.assign(`/scan/${encodeURIComponent(code)}`);
  }

  async function submitContactEnquiry(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    setContactBusy(true);
    setContactError('');
    setContactNotice('');
    try {
      const response = await fetch('/api/backend/enquiries', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          asset_code: null,
          contact_name: fields.get('contact_name'),
          contact_email: fields.get('contact_email'),
          contact_phone: fields.get('contact_phone'),
          company_name: fields.get('company_name') || null,
          message: `${fields.get('enquiry_type')}: ${fields.get('message')}`,
        }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || 'Your enquiry could not be sent. Please try again.');
      setContactNotice(`Thanks — enquiry ${result.enquiry_code} was sent to the team.`);
      form.reset();
    } catch (error) {
      setContactError(error instanceof Error ? error.message : 'Your enquiry could not be sent. Please try again.');
    } finally {
      setContactBusy(false);
    }
  }

  return (
    <>
      <section id="map" className="section section--cream scroll-mt-24">
        <div className="section-heading section-heading--compact">
          <div><p className="eyebrow">Pune location discovery</p><h2>See the city<br />as <span>media.</span></h2></div>
          <p className="section-heading__copy">Explore location pins, see the current status color, and open any placement to inspect its details and scan-to-book path.</p>
        </div>
        <PuneAvailabilityMap snapshot={mapSnapshot} />
      </section>

      <section id="portfolio" className="section section--paper scroll-mt-24">
        <div className="section-heading section-heading--compact">
          <div><p className="eyebrow">Campaign portfolio</p><h2>Work that earns<br /><span>its place.</span></h2></div>
          <p className="section-heading__copy">We publish campaign work only when the placement, execution proof, and permission to share are in place.</p>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {['Outdoor placements', 'Digital out of home', 'Campaign execution'].map((item, index) => <article key={item} className="rounded-2xl border border-[#dedbd1] bg-white p-6"><span className="text-xs font-bold uppercase tracking-[.14em] text-[#95968c]">0{index + 1} · Portfolio</span><h3 className="mt-8 text-lg font-semibold text-[#252923]">{item}</h3><p className="mt-2 text-sm leading-6 text-[#73766d]">No verified public campaign examples are published in this category yet.</p></article>)}
        </div>
      </section>

      <section id="case-studies" className="section section--cream scroll-mt-24">
        <div className="grid gap-8 lg:grid-cols-[.9fr_1.1fr] lg:items-center">
          <div><p className="eyebrow">Case studies</p><h2 className="mt-4 text-4xl font-semibold leading-[.98] tracking-[-.07em] text-[#222720] sm:text-6xl">Evidence before<br /><span className="text-[#9c9f93]">big claims.</span></h2></div>
          <div className="rounded-3xl border border-[#d7d5cc] bg-white p-7 sm:p-9"><p className="text-sm leading-7 text-[#62665d]">Campaign case studies will be published after the campaign is complete, its delivery evidence is reviewed, and the customer approves publication. No unverified reach or performance figures are displayed.</p><a href="#contact" className="mt-5 inline-flex items-center gap-2 text-sm font-bold text-[#273a30]">Ask about campaign planning <ArrowRight size={16} /></a></div>
        </div>
      </section>

      <section id="clients" className="section section--paper scroll-mt-24">
        <div className="mx-auto max-w-3xl text-center"><p className="eyebrow">Our clients and partners</p><h2 className="mt-4 text-4xl font-semibold tracking-[-.07em] text-[#222720] sm:text-6xl">Built around<br /><span className="text-[#9c9f93]">good partnerships.</span></h2><p className="mt-5 text-sm leading-7 text-[#65685f]">Client names and logos are shown only with permission. No partner directory has been configured for public display yet.</p><a href="#contact" className="mt-6 inline-flex items-center gap-2 text-sm font-bold text-[#273a30]">Talk to our team <ArrowRight size={16} /></a></div>
      </section>

      <section id="planning" className="section section--cream scroll-mt-24">
        <div className="grid gap-8 rounded-3xl bg-[#212720] p-7 text-white sm:p-10 lg:grid-cols-[1fr_auto] lg:items-center">
          <div><p className="eyebrow eyebrow--light">Media planning studio</p><h2 className="mt-4 text-3xl font-semibold tracking-[-.06em] sm:text-5xl">Start with your dates,<br />area and budget.</h2><p className="mt-4 max-w-2xl text-sm leading-6 text-white/65">Shortlist placements in the public marketplace, then sign in to build an itemized campaign estimate. Rates and availability remain indicative until confirmed.</p></div>
          <div className="flex flex-wrap gap-3"><a href="#inventory" className="button button--lime">Browse placements <ArrowRight size={16} /></a><Link href="/auth/signin?portal=customer&from=%2Fcustomer-portal%2Festimate-tool" className="button button--outline-light">Open estimate tool <ArrowUpRight size={16} /></Link></div>
        </div>
      </section>

      <section id="qr-book" className="section section--paper scroll-mt-24">
        <div className="grid gap-8 lg:grid-cols-[.85fr_1.15fr] lg:items-center">
          <div><p className="eyebrow">QR banner booking</p><h2 className="mt-4 text-4xl font-semibold tracking-[-.07em] text-[#222720] sm:text-6xl">Scan a spot.<br /><span className="text-[#9c9f93]">Check its status.</span></h2><p className="mt-4 max-w-lg text-sm leading-7 text-[#65685f]">Scan a placement QR or enter its code to see its current status, indicative rate, and next step. A booking request requires sign-in and owner confirmation.</p></div>
          <form onSubmit={openQrPlacement} className="rounded-3xl border border-[#dedbd1] bg-[#f8f7f2] p-6 sm:p-8">
            <label htmlFor="public-qr-code" className="text-xs font-bold uppercase tracking-[.12em] text-[#73766d]">Placement code</label>
            <div className="mt-3 flex flex-col gap-3 sm:flex-row"><input id="public-qr-code" name="asset_code" value={assetCode} onChange={event => { setAssetCode(event.target.value); setQrError(''); }} placeholder="For example, DA-PUN-001" className="min-h-12 min-w-0 flex-1 rounded-xl border border-[#d5d4cb] bg-white px-4 text-sm text-[#20241f] outline-none focus:border-[#829271] focus:ring-2 focus:ring-[#829271]/20" /><button type="submit" className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-[#222920] px-5 text-sm font-bold text-white hover:bg-[#364435]"><QrCode size={17} />Check banner</button></div>
            {qrError && <p role="alert" className="mt-3 text-xs text-rose-700">{qrError}</p>}
            <p className="mt-3 text-xs leading-5 text-[#77796f]">The QR status page shows a booking path; it does not charge or reserve a placement automatically.</p>
          </form>
        </div>
      </section>

      <section id="reviews" className="section section--cream scroll-mt-24">
        <div className="section-heading section-heading--compact">
          <div><p className="eyebrow">Completed campaign reviews</p><h2>Hear from<br /><span>real campaigns.</span></h2></div>
          <a href={reviews?.google_maps_hq_review_url || 'https://www.google.com/maps/search/?api=1&query=DreamsAdverstings+Pune+Maharashtra'} target="_blank" rel="noreferrer" className="text-sm font-bold text-[#273a30]">Google Maps <ArrowUpRight size={15} className="inline" /></a>
        </div>
        {!reviewsLoaded ? <div className="rounded-2xl border border-dashed border-[#ccc9bd] bg-white/60 p-7 text-sm text-[#65685f]">Loading verified reviews…</div> : reviews?.reviews?.length ? <>
          <p className="mb-5 flex items-center gap-2 text-sm font-semibold text-[#4d554b]"><Star size={16} className="fill-[#d5a34c] text-[#d5a34c]" />{reviews.average_rating.toFixed(1)} average from {reviews.total_verified_reviews} verified completed-campaign review{reviews.total_verified_reviews === 1 ? '' : 's'}</p>
          <div className="grid gap-4 md:grid-cols-3">{reviews.reviews.slice(0, 3).map(review => <article key={review.id} className="rounded-2xl border border-[#dedbd1] bg-white p-6"><div className="flex items-center gap-1 text-[#d5a34c]" aria-label={`${review.rating} out of 5 stars`}>{Array.from({ length: review.rating }, (_, i) => <Star key={i} size={14} className="fill-current" />)}</div><h3 className="mt-4 font-semibold text-[#252923]">{review.title}</h3><p className="mt-2 text-sm leading-6 text-[#65685f]">{review.comment}</p><p className="mt-4 text-xs text-[#85877e]">{review.customer_name} · {review.area} · {review.verified_completed_order ? 'Verified completed campaign' : 'Review'}</p></article>)}</div>
        </> : reviews ? <div className="rounded-2xl border border-dashed border-[#ccc9bd] bg-white/60 p-7 text-sm text-[#65685f]">No verified completed-campaign reviews are published yet. We’ll display reviews here after they are submitted and verified.</div> : <div role="status" className="rounded-2xl border border-dashed border-[#ccc9bd] bg-white/60 p-7 text-sm text-[#65685f]">Reviews are temporarily unavailable.</div>}
      </section>

      <section id="contact" className="section section--paper scroll-mt-24">
        <div className="grid gap-8 lg:grid-cols-[.8fr_1.2fr] lg:items-start">
          <div><p className="eyebrow">Contact and enquiries</p><h2 className="mt-4 text-4xl font-semibold tracking-[-.07em] text-[#222720] sm:text-5xl">Tell us what<br />you’re planning.</h2><p className="mt-4 max-w-xl text-sm leading-6 text-[#65685f]">Send a campaign or media partnership enquiry. The team can track it in the owner sales queue. For a specific placement, use “Ask about availability” on its marketplace card.</p><a href="mailto:hello@dreamsadverstings.in?subject=Campaign%20planning%20enquiry" className="mt-5 inline-flex items-center gap-2 text-sm font-bold text-[#273a30]">Email the team <ArrowUpRight size={16} /></a><div className="mt-5"><Link href="/auth/signup/vendor" className="button button--dark">List media <ArrowUpRight size={16} /></Link></div></div>
          <form onSubmit={submitContactEnquiry} className="rounded-3xl border border-[#dedbd1] bg-[#f8f7f2] p-5 sm:p-7">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="text-xs font-bold text-[#4f534b]">Full name<input name="contact_name" required minLength={2} maxLength={255} autoComplete="name" className="mt-2 min-h-11 w-full rounded-xl border border-[#d5d4cb] bg-white px-3.5 text-sm font-normal text-[#20241f] outline-none focus:border-[#829271] focus:ring-2 focus:ring-[#829271]/20" /></label>
              <label className="text-xs font-bold text-[#4f534b]">Work email<input name="contact_email" type="email" required maxLength={255} autoComplete="email" className="mt-2 min-h-11 w-full rounded-xl border border-[#d5d4cb] bg-white px-3.5 text-sm font-normal text-[#20241f] outline-none focus:border-[#829271] focus:ring-2 focus:ring-[#829271]/20" /></label>
              <label className="text-xs font-bold text-[#4f534b]">Mobile / WhatsApp<input name="contact_phone" type="tel" required minLength={8} maxLength={32} autoComplete="tel" className="mt-2 min-h-11 w-full rounded-xl border border-[#d5d4cb] bg-white px-3.5 text-sm font-normal text-[#20241f] outline-none focus:border-[#829271] focus:ring-2 focus:ring-[#829271]/20" /></label>
              <label className="text-xs font-bold text-[#4f534b]">Company <span className="font-normal text-[#85877e]">(optional)</span><input name="company_name" maxLength={255} autoComplete="organization" className="mt-2 min-h-11 w-full rounded-xl border border-[#d5d4cb] bg-white px-3.5 text-sm font-normal text-[#20241f] outline-none focus:border-[#829271] focus:ring-2 focus:ring-[#829271]/20" /></label>
              <label className="text-xs font-bold text-[#4f534b] sm:col-span-2">Enquiry type<select name="enquiry_type" className="mt-2 min-h-11 w-full rounded-xl border border-[#d5d4cb] bg-white px-3.5 text-sm font-normal text-[#20241f] outline-none focus:border-[#829271] focus:ring-2 focus:ring-[#829271]/20"><option>Campaign planning</option><option>Media owner partnership</option><option>Digital screen enquiry</option><option>General question</option></select></label>
              <label className="text-xs font-bold text-[#4f534b] sm:col-span-2">What can we help with?<textarea name="message" required minLength={5} maxLength={4000} rows={4} className="mt-2 w-full rounded-xl border border-[#d5d4cb] bg-white p-3.5 text-sm font-normal text-[#20241f] outline-none focus:border-[#829271] focus:ring-2 focus:ring-[#829271]/20" /></label>
            </div>
            {contactError && <p role="alert" className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{contactError}</p>}
            {contactNotice && <p role="status" className="mt-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900">{contactNotice}</p>}
            <button type="submit" disabled={contactBusy} className="mt-4 inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-[#222920] px-5 text-sm font-bold text-white hover:bg-[#364435] disabled:cursor-wait disabled:opacity-60">{contactBusy ? 'Sending…' : 'Send enquiry'} <ArrowRight size={16} /></button>
            <p className="mt-3 text-[11px] leading-5 text-[#77796f]">We use these details to respond to this enquiry. No booking or payment is created by this form.</p>
          </form>
        </div>
      </section>
    </>
  );
}
