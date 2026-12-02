'use client';

import { useEffect, useState } from 'react';
import { getInventory, isMediaAsset, type InventoryFilters } from '../../lib/api-client';
import type { MediaAsset } from '../../types/marketplace';
import { InventoryCard } from './inventory-card';
import { InventoryFiltersPanel } from './inventory-filters';
import { CampaignOrderDrawer } from './campaign-order-drawer';
import { ActiveSalesBanners } from './active-sales-banners';
import { InventoryAvailabilitySummary } from './inventory-availability-summary';

const PAGE_SIZE = 12;
const MAX_CAMPAIGN_ITEMS = 50;
const SHORTLIST_STORAGE_KEY = 'dreams-campaign-shortlist-v1';

function readSavedShortlist(): MediaAsset[] {
  try {
    const raw = window.sessionStorage.getItem(SHORTLIST_STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(isMediaAsset);
  } catch {
    return [];
  }
}

function readFiltersFromUrl(): InventoryFilters {
  const params = new URLSearchParams(window.location.search);
  const format = params.get('format_code');
  const minPrice = Number(params.get('min_price'));
  const maxPrice = Number(params.get('max_price'));
  const isFormat = ['FL', 'NL', 'BL', 'LED'].includes(format ?? '');

  return {
    area: params.get('area')?.trim() || undefined,
    format_code: isFormat ? format as InventoryFilters['format_code'] : undefined,
    min_price: Number.isFinite(minPrice) && minPrice > 0 ? minPrice : undefined,
    max_price: Number.isFinite(maxPrice) && maxPrice > 0 ? maxPrice : undefined,
    immediate_only: params.get('immediate_only') === 'true' || undefined,
    start_date: params.get('start_date') || undefined,
    end_date: params.get('end_date') || undefined,
  };
}

function syncFiltersToUrl(filters: InventoryFilters) {
  const url = new URL(window.location.href);
  const values: Record<string, string | undefined> = {
    area: filters.area?.trim() || undefined,
    format_code: filters.format_code,
    min_price: filters.min_price ? String(filters.min_price) : undefined,
    max_price: filters.max_price ? String(filters.max_price) : undefined,
    immediate_only: filters.immediate_only ? 'true' : undefined,
    start_date: filters.start_date,
    end_date: filters.end_date,
  };

  for (const [key, value] of Object.entries(values)) {
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }

  window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`);
}

export function InventoryBrowser({ embedded = false, onOrderCreated }: { embedded?: boolean; onOrderCreated?: (orderId: string) => void }) {
  const [filters, setFilters] = useState<InventoryFilters>({});
  const [filtersReady, setFiltersReady] = useState(false);
  const [page, setPage] = useState(0);
  const [items, setItems] = useState<MediaAsset[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [selectedAssets, setSelectedAssets] = useState<MediaAsset[]>([]);
  const [shortlistReady, setShortlistReady] = useState(false);
  const [orderOpen, setOrderOpen] = useState(false);
  const [orderStatus, setOrderStatus] = useState('');

  useEffect(() => {
    setFilters(readFiltersFromUrl());
    setFiltersReady(true);
    setSelectedAssets(readSavedShortlist());
    setShortlistReady(true);
  }, []);

  useEffect(() => {
    if (!shortlistReady) return;
    try {
      window.sessionStorage.setItem(SHORTLIST_STORAGE_KEY, JSON.stringify(selectedAssets));
    } catch {
      // Keep the current page usable when browser storage is disabled or full.
    }
  }, [selectedAssets, shortlistReady]);

  useEffect(() => {
    if (!filtersReady) return;

    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setLoading(true);
      setError('');
      getInventory({ ...filters, limit: PAGE_SIZE, offset: page * PAGE_SIZE }, controller.signal)
        .then((result) => {
          setItems(result.items);
          setTotal(result.total);
        })
        .catch((reason: unknown) => {
          if (reason instanceof DOMException && reason.name === 'AbortError') return;
          setError(reason instanceof Error ? reason.message : 'Unable to load inventory.');
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    }, 180);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [filters, filtersReady, page, reloadKey]);

  function updateFilter<Key extends keyof InventoryFilters>(key: Key, value: InventoryFilters[Key]) {
    setPage(0);
    const next = { ...filters, [key]: value };
    if (key === 'start_date' && value && next.end_date && next.end_date < String(value)) {
      next.end_date = undefined;
    }
    syncFiltersToUrl(next);
    setFilters(next);
  }

  function clearFilters() {
    setFilters({});
    setPage(0);
    syncFiltersToUrl({});
  }

  function toggleSelection(asset: MediaAsset) {
    setOrderStatus('');
    const alreadySelected = selectedAssets.some((selected) => selected.id === asset.id);
    if (!alreadySelected && selectedAssets.length >= MAX_CAMPAIGN_ITEMS) {
      setOrderStatus(`Campaign requests can include up to ${MAX_CAMPAIGN_ITEMS} placements.`);
      return;
    }
    setSelectedAssets((current) => alreadySelected
      ? current.filter((selected) => selected.id !== asset.id)
      : [...current, asset]);
  }

  function removeSelection(assetId: string) {
    setSelectedAssets((current) => current.filter((asset) => asset.id !== assetId));
  }

  const hasFilters = Boolean(filters.area || filters.format_code || filters.min_price || filters.max_price || filters.immediate_only || filters.start_date || filters.end_date);
  const totalPages = Math.ceil(total / PAGE_SIZE);

  return (
    <section id={embedded ? 'customer-marketplace' : 'inventory'} className="inventory-browser" aria-labelledby="inventory-title">
      <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-lime-300">Pune media inventory</p>
          <h2 id="inventory-title" className="mt-2 text-3xl font-bold tracking-tight text-white sm:text-4xl">Find the right place to be seen.</h2>
          <p className="mt-3 max-w-2xl text-slate-300">Browse listed outdoor and digital placements. Rates and availability are indicative until confirmed with the media owner.</p>
        </div>
        <span className="rounded-full border border-white/20 bg-white/5 px-3 py-1.5 text-xs font-semibold text-white">Sample inventory · verify before booking</span>
      </div>

      <InventoryAvailabilitySummary />
      <ActiveSalesBanners placement="marketplace" compact />

      <InventoryFiltersPanel filters={filters} onChange={updateFilter} />

      {(filters.start_date || filters.end_date) && !(filters.start_date && filters.end_date) ? (
        <p className="-mt-4 mb-6 text-xs text-amber-200" role="status">Choose both campaign dates to filter availability.</p>
      ) : null}

      <div className="mb-4 flex items-center justify-between text-sm text-slate-300" aria-live="polite">
        <span>{loading ? 'Loading placements…' : `${total} placement${total === 1 ? '' : 's'} found`}</span>
        {hasFilters ? <button type="button" onClick={clearFilters} className="font-semibold text-lime-300 hover:text-white">Clear filters</button> : null}
      </div>

      {error ? (
        <div role="alert" className="rounded-2xl border border-rose-200 bg-rose-50 p-5 text-sm text-rose-900">
          <p className="font-semibold">Inventory could not be loaded.</p>
          <p className="mt-1">{error}</p>
          <button type="button" onClick={() => setReloadKey((current) => current + 1)} className="mt-3 font-semibold underline">Try again</button>
        </div>
      ) : null}

      {!error && !loading && items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-white/20 bg-white/5 px-6 py-12 text-center text-slate-300">No placements match those filters. Try a different area or budget.</div>
      ) : null}

      {!error && loading && items.length === 0 ? <InventorySkeleton /> : null}

      {!error && items.length > 0 ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" aria-busy={loading}>
            {items.map((asset) => <InventoryCard key={asset.id} asset={asset} selected={selectedAssets.some((selected) => selected.id === asset.id)} selectionLimitReached={selectedAssets.length >= MAX_CAMPAIGN_ITEMS} onToggleSelection={toggleSelection} />)}
          </div>
          {totalPages > 1 ? (
            <nav aria-label="Inventory pages" className="mt-7 flex items-center justify-center gap-4">
              <button type="button" disabled={page === 0 || loading} onClick={() => setPage((current) => Math.max(0, current - 1))} className="rounded-lg border border-white/20 bg-white/5 px-4 py-2 text-sm font-semibold text-white disabled:opacity-45">Previous</button>
              <span className="text-sm text-slate-300">Page {page + 1} of {totalPages}</span>
              <button type="button" disabled={(page + 1) * PAGE_SIZE >= total || loading} onClick={() => setPage((current) => current + 1)} className="rounded-lg border border-white/20 bg-white/5 px-4 py-2 text-sm font-semibold text-white disabled:opacity-45">Next</button>
            </nav>
          ) : null}
        </>
      ) : null}

      {selectedAssets.length > 0 ? (
        <aside className="fixed inset-x-3 bottom-3 z-[60] mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/15 bg-[#171d18]/95 p-3 text-white shadow-2xl backdrop-blur-lg sm:bottom-5 sm:px-5 sm:py-4" aria-label="Campaign shortlist" aria-live="polite">
          <div>
            <p className="text-sm font-bold">{selectedAssets.length} placement{selectedAssets.length === 1 ? '' : 's'} selected</p>
            <p className="mt-0.5 text-[11px] text-white/55">Selection is saved for this browser session.</p>
          </div>
          <div className="flex items-center gap-3">
            <button type="button" onClick={() => { setSelectedAssets([]); setOrderStatus(''); }} className="px-2 py-2 text-xs font-semibold text-white/60 hover:text-white">Clear selection</button>
            <button type="button" onClick={() => setOrderOpen(true)} className="min-h-11 rounded-xl bg-lime-300 px-4 py-2.5 text-xs font-bold text-slate-950 transition hover:bg-lime-200">Review campaign <span aria-hidden="true">→</span></button>
          </div>
        </aside>
      ) : null}

      {orderStatus ? <div role="status" className="fixed bottom-24 left-1/2 z-[61] w-[min(92vw,36rem)] -translate-x-1/2 rounded-xl border border-lime-300/30 bg-[#171d18] px-4 py-3 text-sm text-lime-100 shadow-xl">{orderStatus}</div> : null}
      {orderOpen && selectedAssets.length ? (
        <CampaignOrderDrawer
          assets={selectedAssets}
          onClose={() => setOrderOpen(false)}
          onRemove={removeSelection}
          onOrderCreated={(orderId) => {
            setSelectedAssets([]);
            setOrderOpen(false);
            if (onOrderCreated) onOrderCreated(orderId);
            else window.location.assign(`/customer-portal?view=requests&order_id=${encodeURIComponent(orderId)}`);
          }}
        />
      ) : null}
    </section>
  );
}

function InventorySkeleton() {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" aria-label="Loading media placements">
      {Array.from({ length: 3 }, (_, index) => (
        <div key={index} aria-hidden="true" className="overflow-hidden rounded-xl border border-white/10 bg-[#f4f2ed]">
          <div className="h-48 animate-pulse bg-slate-300" />
          <div className="space-y-4 p-4"><div className="h-4 w-3/4 animate-pulse rounded bg-slate-200" /><div className="h-3 w-1/2 animate-pulse rounded bg-slate-200" /><div className="mt-8 h-10 animate-pulse bg-slate-200" /></div>
        </div>
      ))}
    </div>
  );
}
