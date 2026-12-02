'use client';

import { useState } from 'react';
import Link from 'next/link';
import { ArrowUpRight, Menu, QrCode, X } from 'lucide-react';

const navigation = [
  { label: 'About', href: '/#about' },
  { label: 'Services', href: '/#services' },
  { label: 'Marketplace', href: '/#inventory' },
  { label: 'Pune map', href: '/#map' },
];
const additionalNavigation = [
  { label: 'Portfolio', href: '/#portfolio' },
  { label: 'Case studies', href: '/#case-studies' },
  { label: 'Our clients', href: '/#clients' },
  { label: 'Reviews & Google Maps', href: '/#reviews' },
  { label: 'How it works', href: '/#how-it-works' },
  { label: 'Planning', href: '/#planning' },
  { label: 'Contact', href: '/#contact' },
];

type CustomerTab = 'overview' | 'inventory' | 'requests' | 'bookings' | 'checkout' | 'payments' | 'saved' | 'notifications' | 'account';

export function SiteHeader({ customerName, customerPortal = false, onCustomerTab }: {
  customerName?: string;
  customerPortal?: boolean;
  onCustomerTab?: (tab: CustomerTab) => void;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const closeMenu = () => setMenuOpen(false);

  return (
    <header className={`site-header${customerPortal ? ' site-header--customer' : ''}`}>
      <div className="site-header__inner">
        <Link href={customerPortal ? '/customer-portal' : '/'} className="brand" aria-label={customerPortal ? 'DreamsAdverstings customer workspace' : 'DreamsAdverstings home'}><span className="brand__symbol">D</span><span>Dreams<span className="brand__accent">Adverstings</span></span></Link>
        {customerPortal ? null : <nav className="site-nav" aria-label="Main navigation">
          {navigation.map((item) => <Link key={item.label} href={item.href}>{item.label}</Link>)}
          <details className="site-nav__more">
            <summary>More</summary>
            <div className="site-nav__more-menu">
              <section><p>Explore</p>{additionalNavigation.slice(0, 3).map((item) => <Link key={item.label} href={item.href}>{item.label}</Link>)}<Link href="/vendor-partners">For media owners</Link></section>
              <section><p>Plan & support</p>{additionalNavigation.slice(3).map((item) => <Link key={item.label} href={item.href}>{item.label}</Link>)}</section>
            </div>
          </details>
        </nav>}
        <div className="site-header__actions">{customerPortal ? <><span className="customer-site-header__greeting">{customerName ? `Hi, ${customerName.split(' ')[0]}` : 'Customer'}</span><button type="button" className="header-cta" onClick={() => onCustomerTab?.('inventory')}>Browse media <ArrowUpRight size={15} /></button></> : <><Link href="/#qr-book" className="site-header__quick" aria-label="Open scan-to-book QR tools"><QrCode size={17} /> <span>Scan QR</span></Link><Link href="/auth/signin" className="site-header__login">Sign in</Link><Link href="/auth/signup/customer" className="header-cta">Plan a campaign <ArrowUpRight size={15} /></Link></>}</div>
        {!customerPortal ? <div className="mobile-menu">
          <button type="button" className="mobile-menu__toggle" aria-label={menuOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={menuOpen} aria-controls="mobile-navigation" onClick={() => setMenuOpen((open) => !open)}>{menuOpen ? <X size={21} /> : <Menu size={21} />}</button>
          {menuOpen && !customerPortal ? <nav id="mobile-navigation" className="mobile-menu__panel" aria-label="Mobile navigation">
            <>
            <Link href="/#qr-book" className="mobile-menu__qr" onClick={closeMenu}><QrCode size={17} /> Scan a placement QR</Link>
            {navigation.map((item) => <Link key={item.label} href={item.href} onClick={closeMenu}>{item.label}</Link>)}
            <details className="mobile-menu__more"><summary>More links</summary>{additionalNavigation.map((item) => <Link key={item.label} href={item.href} onClick={closeMenu}>{item.label}</Link>)}</details>
            <Link href={customerName ? '/customer-portal' : '/auth/signin'} onClick={closeMenu}>{customerName ? `Account · ${customerName}` : 'Sign in'}</Link>
            <Link href={customerName ? '/#inventory' : '/auth/signup/customer'} className="mobile-menu__cta" onClick={closeMenu}>{customerName ? 'Browse media' : 'Plan a campaign'} <ArrowUpRight size={15} /></Link>
            </>
          </nav> : null}
        </div> : null}
      </div>
    </header>
  );
}
