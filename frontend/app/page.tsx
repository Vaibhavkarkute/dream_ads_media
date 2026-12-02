import type { Metadata } from 'next';
import Link from 'next/link';
import { ArrowDown, ArrowRight, ArrowUpRight, MapPin, MoveUpRight, Sparkles } from 'lucide-react';
import { InventoryBrowser } from '../components/marketplace/inventory-browser';
import { ActiveSalesBanners } from '../components/marketplace/active-sales-banners';
import { InventoryAvailabilitySummary } from '../components/marketplace/inventory-availability-summary';
import { PublicMediaMap } from '../components/marketplace/public-media-map';
import { PublicPlatformSections, PublicServiceCatalog } from '../components/public-platform-sections';
import { SiteHeader } from '../components/site-header';
import { SiteFooter } from '../components/site-footer';

export const metadata: Metadata = {
  title: 'Outdoor Advertising in Pune | DreamsAdverstings',
  description: 'Explore Pune outdoor and digital media listings, compare locations and indicative rates, plan a campaign, and request availability.',
};

const formats = [
  { number: '01', name: 'Billboards', note: 'Own the skyline', area: 'Mumbai · Pune · Bengaluru', image: 'photo-1480714378408-67cf0d13bc1b', tone: 'format-card--billboard' },
  { number: '02', name: 'Digital screens', note: 'Make every second count', area: 'Malls · Transit · Retail', image: 'photo-1519608487953-e999c86e7455', tone: 'format-card--digital' },
  { number: '03', name: 'Transit media', note: 'Meet people in motion', area: 'Metro · Bus · Airport', image: 'photo-1519501025264-65ba15a82390', tone: 'format-card--transit' },
  { number: '04', name: 'Street furniture', note: 'Show up in the everyday', area: 'Shelters · Kiosks · Urban', image: 'photo-1511818966892-d7d671e672a2', tone: 'format-card--street' },
];

const steps = [
  { no: '01', title: 'Tell us what you’re building', body: 'Share your audience, cities, dates and budget. We’ll shape a plan around the brief.' },
  { no: '02', title: 'Explore real media options', body: 'Compare locations, formats and indicative rates. Shortlist the placements that fit.' },
  { no: '03', title: 'Launch with confidence', body: 'Our team confirms availability, production details and the final campaign quote.' },
];

const campaignImages = [
  { image: 'photo-1497366754035-f200968a6e72', label: 'City scale', className: 'campaign-shot campaign-shot--one' },
  { image: 'photo-1519608487953-e999c86e7455', label: 'After dark', className: 'campaign-shot campaign-shot--two' },
  { image: 'photo-1519501025264-65ba15a82390', label: 'On the move', className: 'campaign-shot campaign-shot--three' },
];

function Photo({ image, label, className = '' }: { image: string; label: string; className?: string }) {
  return <div role="img" aria-label={label} className={`photo ${className}`} style={{ backgroundImage: `url(https://images.unsplash.com/${image}?auto=format&fit=crop&w=1500&q=85)` }} />;
}

export default function HomePage() {
  return (
    <main className="site-shell">
      <SiteHeader />
      <section id="home" className="hero" aria-labelledby="hero-title">
        <Photo image="photo-1480714378408-67cf0d13bc1b" label="A bright city skyline at dusk" className="hero__photo" />
        <div className="hero__shade" />
        <div className="hero__content">
          <p className="eyebrow eyebrow--light"><span className="eyebrow__dot" /> Outdoor media, made easier <span className="eyebrow__line" /> Pune · India</p>
          <h1 id="hero-title">Make your<br />brand <span>unmissable.</span></h1>
          <div className="hero__bottom">
            <p>Big ideas deserve a place in the real world. Find the right outdoor media, build your campaign and show up where India moves.</p>
            <a href="#inventory" className="button button--lime">Explore the marketplace <ArrowDown size={17} strokeWidth={2.2} /></a>
          </div>
        </div>
        <div className="hero__side-note"><span>01 / 04</span><span>OUTDOOR · DIGITAL · TRANSIT</span></div>
        <a href="#formats" className="hero__scroll" aria-label="Scroll to explore formats"><ArrowDown size={16} /></a>
        <div className="hero__badge"><Sparkles size={17} /><span>Make every<br />impression count.</span></div>
      </section>

      <section className="intro-strip" aria-label="Our approach">
        <div className="intro-strip__lead"><span className="eyebrow">The world is your media</span><p>We connect brands with the places people already are.</p></div>
        <div className="intro-strip__metrics"><div><strong>01</strong><span>One clear<br />campaign plan</span></div><div><strong>∞</strong><span>Ways to show<br />up in the world</span></div><div><strong>↗</strong><span>Built around<br />your audience</span></div></div>
      </section>

      <ActiveSalesBanners placement="homepage" />
      <section className="section section--paper !pb-0" aria-label="Pune marketplace status"><InventoryAvailabilitySummary /></section>

      <PublicMediaMap />

      <section id="formats" className="section section--paper">
        <div className="section-heading">
          <div><p className="eyebrow">Find your kind of impact</p><h2>More than a<br /><span>place to advertise.</span></h2></div>
          <p className="section-heading__copy">From landmark billboards to the screen above your morning coffee. Explore media built for the moments that matter.</p>
        </div>
        <div className="format-grid">
          {formats.map((format) => (
            <a key={format.number} href="#inventory" className={`format-card ${format.tone}`}>
              <Photo image={format.image} label={`${format.name} in an urban setting`} className="format-card__photo" />
              <span className="format-card__number">{format.number}</span>
              <span className="format-card__arrow"><ArrowUpRight size={20} /></span>
              <span className="format-card__content"><span className="format-card__note">{format.note}</span><strong>{format.name}</strong><span>{format.area}</span></span>
            </a>
          ))}
        </div>
        <div className="section-link-row"><span>One marketplace. Every way to get noticed.</span><a href="#inventory" className="text-link">Browse all media <ArrowRight size={16} /></a></div>
      </section>

      <section id="about" className="campaign-section scroll-mt-24">
        <div className="campaign-section__visual">
          <div className="campaign-composition">
            {campaignImages.map((item) => <div key={item.label} className={item.className}><Photo image={item.image} label={item.label} /></div>)}
            <div className="campaign-stamp"><span>IDEAS<br />OUT IN<br />THE WORLD</span><MoveUpRight size={22} /></div>
            <div className="campaign-caption"><span>CAMPAIGN / 2026</span><span>THE CITY IS YOUR CANVAS</span></div>
          </div>
        </div>
        <div className="campaign-section__copy">
          <p className="eyebrow eyebrow--light">About DreamsAdverstings</p>
          <h2>Outdoor media,<br />made <em>clearer.</em></h2>
          <p>DreamsAdverstings brings Pune outdoor and digital media listings into one place. Advertisers can compare locations and indicative rates, request availability, and follow campaign requests in a customer workspace. Media owners can submit properties for review.</p>
          <Link href="/#inventory" className="button button--outline-light">Explore listed media <ArrowUpRight size={17} /></Link>
          <div className="campaign-proof"><span className="campaign-proof__icon"><MapPin size={18} /></span><span>Made for the streets, stations, skylines and everyday rituals of India.</span></div>
        </div>
      </section>

      <PublicServiceCatalog />

      <section id="how-it-works" className="section section--cream">
        <div className="section-heading section-heading--compact">
          <div><p className="eyebrow">No mystery. Just momentum.</p><h2>From first thought<br />to <span>first impression.</span></h2></div>
          <p className="section-heading__copy">A thoughtful process keeps your team moving and your campaign grounded in what’s possible.</p>
        </div>
        <div className="steps-grid">
          {steps.map((step) => <article className="step-card" key={step.no}><span className="step-card__no">{step.no}</span><span className="step-card__icon"><ArrowUpRight size={18} /></span><h3>{step.title}</h3><p>{step.body}</p><span className="step-card__rule" /></article>)}
        </div>
      </section>

      <section id="inventory" className="marketplace-section">
        <div className="marketplace-section__heading"><div><p className="eyebrow eyebrow--light">The Dreams marketplace</p><h2>Find a spot<br />worth <em>remembering.</em></h2></div><p>Browse outdoor media in Pune. Search by area, compare formats and shortlist placements for your next campaign.</p></div>
        <InventoryBrowser />
      </section>

      <PublicPlatformSections />

      <section className="owner-cta">
        <div className="owner-cta__mark">D<span>.</span></div>
        <div><p className="eyebrow">For media owners</p><h2>Your media has a story.<br /><span>Let more brands see it.</span></h2></div>
        <p>Bring your inventory to the marketplace. Connect with advertisers looking for their next great location.</p>
          <Link href="/vendor-partners" className="button button--dark">Partner with us <ArrowUpRight size={17} /></Link>
      </section>

      <section className="closing-cta">
        <div className="closing-cta__orb" />
        <p className="eyebrow eyebrow--light">Good things start out there.</p>
        <h2>Have a big idea?<br /><em>Let’s put it out there.</em></h2>
        <Link href="/auth/signup/customer" className="button button--lime">Start planning <ArrowUpRight size={17} /></Link>
        <span className="closing-cta__note">YOUR CITY IS WAITING.</span>
      </section>

      <SiteFooter />
    </main>
  );
}
