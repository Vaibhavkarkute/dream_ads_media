import type { Metadata } from 'next';
import Link from 'next/link';
import { ArrowRight, BadgeCheck, BarChart3, CalendarDays, Camera, ClipboardCheck, MapPin, ShieldCheck } from 'lucide-react';
import { SiteHeader } from '../../components/site-header';

export const metadata: Metadata = {
  title: 'Media Owner Partnerships | DreamsAdverstings Pune',
  description: 'List and manage outdoor and digital media placements across Pune with DreamsAdverstings.',
};

const benefits = [
  { icon: MapPin, title: 'Show each placement clearly', copy: 'Add corridor, facing, dimensions, media type and indicative monthly rate so campaign teams can understand the property.' },
  { icon: CalendarDays, title: 'Keep dates current', copy: 'Manage availability windows from the partner workspace. Submitted changes stay tied to your approved inventory.' },
  { icon: ClipboardCheck, title: 'A clear review path', copy: 'New listings remain private while the team reviews ownership, permit and safety details.' },
  { icon: Camera, title: 'Document campaign delivery', copy: 'Upload installation and proof-of-display photos for admin review when a confirmed campaign is active.' },
];

const steps = [
  ['01', 'Create your partner account', 'Add your business details, mobile number and municipal media permit reference.'],
  ['02', 'Submit a placement', 'Provide location, format, dimensions, indicative rate and coordinates.'],
  ['03', 'Complete verification', 'The operations team reviews the listing before it can appear in public inventory.'],
  ['04', 'Manage campaign work', 'Maintain dates, respond to confirmed campaign work and submit display evidence.'],
];

export default function VendorPartnersPage() {
  return <main className="min-h-screen bg-[#f4f3ed] text-[#20241f]">
    <SiteHeader />
    <section className="relative overflow-hidden bg-[#17251e] px-5 py-20 text-white sm:px-8 lg:py-28">
      <div className="absolute -right-24 -top-28 h-[440px] w-[440px] rounded-full border border-white/10" />
      <div className="absolute -right-4 top-0 h-[340px] w-[340px] rounded-full border border-white/10" />
      <div className="relative mx-auto grid max-w-7xl items-center gap-12 lg:grid-cols-[1.1fr_.9fr]">
        <div>
          <p className="eyebrow eyebrow--light"><span className="eyebrow__dot" /> Media owner partnerships · Pune</p>
          <h1 className="mt-6 max-w-3xl text-5xl font-semibold tracking-[-.07em] sm:text-6xl lg:text-7xl">Your media deserves<br /><span className="text-[#d8e66a]">to be found.</span></h1>
          <p className="mt-6 max-w-2xl text-base leading-7 text-white/70">Bring outdoor and digital placements into one organized workspace. Keep listing details and availability together, then follow each submission through the verification process.</p>
          <div className="mt-8 flex flex-wrap gap-3"><Link href="/auth/signup/vendor" className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-[#d8e66a] px-5 text-sm font-bold text-[#17251e] hover:bg-[#e5ef9a]">Become a media partner <ArrowRight size={16} /></Link><Link href="/#inventory" className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-white/25 px-5 text-sm font-semibold text-white hover:bg-white/10">Explore the marketplace <ArrowRight size={16} /></Link></div>
          <p className="mt-5 flex items-center gap-2 text-xs text-white/55"><ShieldCheck size={15} /> Listings are reviewed before publication. Availability and rates are confirmed per campaign.</p>
        </div>
        <div className="relative rounded-[2rem] border border-white/15 bg-white/[.06] p-4 shadow-2xl backdrop-blur sm:p-6">
          <div className="rounded-3xl bg-[#e5e5d9] p-5 text-[#20241f] sm:p-7">
            <div className="flex items-start justify-between gap-4"><div><p className="text-[10px] font-bold uppercase tracking-[.18em] text-[#747a69]">Partner workspace</p><h2 className="mt-2 text-2xl font-semibold tracking-tight">One view for your media</h2></div><span className="grid h-11 w-11 place-items-center rounded-2xl bg-[#17251e] text-[#d8e66a]"><BarChart3 size={21} /></span></div>
            <div className="mt-6 grid grid-cols-2 gap-3"><div className="rounded-2xl bg-white p-4"><p className="text-xs font-semibold text-slate-500">Your listings</p><p className="mt-2 text-lg font-bold">Managed by you</p><p className="mt-1 text-xs text-slate-500">Pending review until approved</p></div><div className="rounded-2xl bg-white p-4"><p className="text-xs font-semibold text-slate-500">Availability</p><p className="mt-2 text-lg font-bold">Date windows</p><p className="mt-1 text-xs text-slate-500">Update your calendar</p></div></div>
            <div className="mt-3 flex items-start gap-3 rounded-2xl bg-[#17251e] p-4 text-white"><span className="mt-0.5 text-[#d8e66a]"><BadgeCheck size={18} /></span><div><p className="text-sm font-bold">A review before going live</p><p className="mt-1 text-xs leading-5 text-white/65">Your new placement stays private while the team verifies the details.</p></div></div>
            <p className="mt-4 text-[10px] leading-4 text-[#73796b]">Illustrative workspace preview · no live inventory or revenue figures shown</p>
          </div>
        </div>
      </div>
    </section>

    <section className="px-5 py-16 sm:px-8 sm:py-20">
      <div className="mx-auto max-w-7xl">
        <div className="max-w-2xl"><p className="text-xs font-bold uppercase tracking-[.16em] text-[#68775f]">Built for media owners</p><h2 className="mt-3 text-4xl font-semibold tracking-[-.06em] sm:text-5xl">A better way to manage<br />the details behind a site.</h2></div>
        <div className="mt-9 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{benefits.map(({ icon: Icon, title, copy }, index) => <article key={title} className="rounded-3xl border border-[#dfded4] bg-white p-6"><span className="grid h-11 w-11 place-items-center rounded-2xl bg-[#eef0e3] text-[#3e5943]"><Icon size={20} /></span><p className="mt-7 text-[10px] font-bold uppercase tracking-[.16em] text-[#96998c]">0{index + 1} · Partner tools</p><h3 className="mt-2 text-lg font-semibold">{title}</h3><p className="mt-3 text-sm leading-6 text-[#656a60]">{copy}</p></article>)}</div>
      </div>
    </section>

    <section className="bg-[#e8e9dd] px-5 py-16 sm:px-8 sm:py-20">
      <div className="mx-auto max-w-7xl"><p className="text-xs font-bold uppercase tracking-[.16em] text-[#68775f]">How partnership works</p><div className="mt-3 grid gap-8 lg:grid-cols-[.7fr_1.3fr]"><h2 className="text-4xl font-semibold tracking-[-.06em] sm:text-5xl">From your first listing<br />to campaign delivery.</h2><div className="grid gap-3 sm:grid-cols-2">{steps.map(([number, title, copy]) => <article key={number} className="rounded-2xl border border-[#d4d6c8] bg-white/70 p-5"><span className="text-xs font-bold text-[#87916c]">{number}</span><h3 className="mt-3 font-semibold">{title}</h3><p className="mt-2 text-sm leading-6 text-[#656a60]">{copy}</p></article>)}</div></div></div>
    </section>

    <section className="px-5 py-16 sm:px-8 sm:py-20"><div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-7 rounded-[2rem] bg-[#17251e] p-7 text-white sm:p-10 lg:flex-row lg:items-center"><div><p className="text-xs font-bold uppercase tracking-[.16em] text-[#d8e66a]">Ready to get started?</p><h2 className="mt-3 text-3xl font-semibold tracking-[-.05em] sm:text-4xl">Bring your next placement into view.</h2><p className="mt-3 max-w-2xl text-sm leading-6 text-white/65">Create a partner account to submit your first listing. You can track review status from the vendor workspace.</p></div><Link href="/auth/signup/vendor" className="inline-flex min-h-12 shrink-0 items-center gap-2 rounded-xl bg-[#d8e66a] px-5 text-sm font-bold text-[#17251e]">Start partner onboarding <ArrowRight size={16} /></Link></div></section>
  </main>;
}
