import Link from 'next/link';
import { ArrowUpRight } from 'lucide-react';

export function SiteFooter() {
  return <footer className="site-footer">
    <div className="site-footer__main"><Link href="/" className="brand brand--footer"><span className="brand__symbol">D</span><span>Dreams<span className="brand__accent">Adverstings</span></span></Link><p>Make your brand<br />part of the everyday.</p><a href="mailto:hello@dreamsadverstings.in" className="site-footer__email">hello@dreamsadverstings.in <ArrowUpRight size={16} /></a></div>
    <nav className="site-footer__directory" aria-label="Public website pages">
      <p>Explore DreamsAdverstings</p>
      <div><a href="/#home">Home</a><a href="/#about">About us</a><a href="/#services">Services</a><a href="/#inventory">Marketplace &amp; media details</a><a href="/#map">Pune map</a><a href="/#portfolio">Portfolio</a><a href="/#case-studies">Case studies</a><a href="/#clients">Our clients</a><a href="/#planning">Media planning</a><a href="/#contact">Contact</a><a href="/#qr-book">QR banner booking</a><a href="/#reviews">Reviews &amp; Google Maps</a><a href="/#how-it-works">How it works</a><Link href="/vendor-partners">Media owner partnerships</Link></div>
      <p className="site-footer__portal-title">Portals &amp; governance</p>
      <div><Link href="/auth/signin?portal=customer">Customer campaign portal</Link><Link href="/auth/signin?portal=vendor">Vendor / media owner portal</Link><Link href="/auth/signin?portal=admin">Owner &amp; staff portal</Link><Link href="/auth/signin?portal=admin">Developer control plane · role-based</Link></div>
    </nav>
    <div className="site-footer__bottom"><span>© {new Date().getFullYear()} DreamsAdverstings · Pune, India</span><div><Link href="/auth/signin">Portal sign in</Link><Link href="/vendor-partners">Media owner partnerships</Link><a href="/#inventory">Marketplace</a></div><span>OOH · DOOH · INDIA</span></div>
  </footer>;
}
