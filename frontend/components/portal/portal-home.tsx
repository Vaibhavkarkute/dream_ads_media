import Link from 'next/link';

export type PortalKind = 'customer' | 'vendor' | 'owner';

const content = {
  customer: {
    label: 'Advertiser workspace',
    title: 'Plan your next campaign.',
    description: 'Explore available media, compare locations and work with our team to confirm a booking and final quote.',
    actions: [
      { title: 'Explore marketplace', body: 'Browse Pune placements by area, format and indicative monthly budget.', href: '/#inventory', cta: 'Find placements' },
      { title: 'Estimate campaign cost', body: 'Build an indicative cost breakdown with server-calculated placement rates and GST.', href: '/customer-portal/estimate-tool', cta: 'Open estimate tool' },
      { title: 'Campaign support', body: 'Talk through campaign dates, printing requirements and the quotation process.', href: 'mailto:hello@dreamsadverstings.in', cta: 'Contact the team' },
    ],
  },
  vendor: {
    label: 'Media partner workspace',
    title: 'Manage your media partnership.',
    description: 'Keep your listing and compliance information ready while our team verifies inventory and availability.',
    actions: [
      { title: 'Review marketplace', body: 'See how placements are presented to advertisers and check indicative rates.', href: '/#inventory', cta: 'View placements' },
      { title: 'Partner support', body: 'Contact the team about business verification, permits or listing updates.', href: 'mailto:hello@dreamsadverstings.in', cta: 'Contact partner team' },
    ],
  },
  owner: {
    label: 'Operations workspace',
    title: 'Marketplace operations.',
    description: 'Review public listings and coordinate inventory, booking and finance workflows with your team.',
    actions: [
      { title: 'Public inventory', body: 'Review how approved listings appear in the marketplace.', href: '/#inventory', cta: 'Open marketplace' },
      { title: 'Operations support', body: 'Coordinate setup or request access to current back-office workflows.', href: 'mailto:hello@dreamsadverstings.in', cta: 'Contact support' },
    ],
  },
} as const;

export function PortalHome({ portal }: { portal: PortalKind }) {
  const current = content[portal];
  const activeHref = portal === 'customer' ? '/customer-portal' : portal === 'vendor' ? '/vendor-portal' : '/owner-admin-portal';
  return (
    <main className="min-h-screen bg-slate-100 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4 sm:px-8">
          <Link href="/" className="text-sm font-extrabold tracking-tight text-slate-950">Dreams<span className="text-amber-700">Adverstings</span></Link>
          <span className="hidden rounded-full bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-600 sm:inline">{current.label}</span>
          <Link href="/auth/signin" className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50">Switch account</Link>
        </div>
      </header>
      <div className="mx-auto grid max-w-7xl gap-7 px-5 py-8 sm:px-8 lg:grid-cols-[220px_minmax(0,1fr)] lg:py-10">
        <aside className="rounded-2xl border border-slate-200 bg-white p-4 lg:min-h-[540px]">
          <p className="px-3 pb-3 text-[11px] font-bold uppercase tracking-[0.16em] text-slate-400">Workspace</p>
          <nav className="grid gap-1" aria-label="Portal navigation">
            <Link href={activeHref} aria-current="page" className="rounded-xl bg-slate-950 px-3 py-2.5 text-sm font-semibold text-white">Overview</Link>
            <Link href="/#inventory" className="rounded-xl px-3 py-2.5 text-sm font-medium text-slate-600 hover:bg-slate-50 hover:text-slate-950">Marketplace</Link>
            <a href="mailto:hello@dreamsadverstings.in" className="rounded-xl px-3 py-2.5 text-sm font-medium text-slate-600 hover:bg-slate-50 hover:text-slate-950">Help & support</a>
          </nav>
          <div className="mt-8 rounded-xl bg-amber-50 p-3.5 text-xs leading-5 text-amber-950"><strong className="block">Listings are indicative.</strong> Verify media ownership, permits, availability and final pricing before a booking is confirmed.</div>
        </aside>
        <section>
          <div className="rounded-2xl bg-slate-950 px-6 py-8 text-white sm:px-8 sm:py-10">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-amber-300">{current.label}</p>
            <h1 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">{current.title}</h1>
            <p className="mt-3 max-w-2xl text-sm leading-6 text-slate-300">{current.description}</p>
          </div>
          <div className="mt-6 grid gap-4 md:grid-cols-2">
            {current.actions.map((action) => <article key={action.title} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"><h2 className="text-base font-bold text-slate-950">{action.title}</h2><p className="mt-2 min-h-12 text-sm leading-6 text-slate-600">{action.body}</p><Link href={action.href} className="mt-4 inline-flex rounded-xl bg-amber-400 px-4 py-2.5 text-sm font-bold text-slate-950 hover:bg-amber-300">{action.cta}<span aria-hidden="true" className="ml-2">→</span></Link></article>)}
          </div>
          <div className="mt-6 rounded-2xl border border-slate-200 bg-white p-5 text-sm leading-6 text-slate-600 sm:p-6"><h2 className="font-bold text-slate-950">Need access to a booking or account record?</h2><p className="mt-1">Contact the DreamsAdverstings team so they can verify your identity and help with your request.</p><a href="mailto:hello@dreamsadverstings.in" className="mt-3 inline-block font-semibold text-amber-800 underline underline-offset-2">hello@dreamsadverstings.in</a></div>
        </section>
      </div>
    </main>
  );
}
