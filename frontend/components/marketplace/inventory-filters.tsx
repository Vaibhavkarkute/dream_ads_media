import type { InventoryFilters } from '../../lib/api-client';

interface InventoryFiltersPanelProps {
  filters: InventoryFilters;
  onChange: <Key extends keyof InventoryFilters>(key: Key, value: InventoryFilters[Key]) => void;
}

const controlClassName = 'mt-1.5 w-full rounded-xl border border-white/15 bg-[#1e231e] px-3 py-2.5 text-sm text-white outline-none transition focus:border-lime-300 focus:ring-2 focus:ring-lime-200/20';

export function InventoryFiltersPanel({ filters, onChange }: InventoryFiltersPanelProps) {
  return (
    <div className="mb-7 grid gap-3 rounded-2xl border border-white/10 bg-[#2b302a] p-4 shadow-sm md:grid-cols-2 md:p-5 lg:grid-cols-3">
      <label className="block text-xs font-semibold text-slate-300">
        Area or corridor
        <input
          type="search"
          value={filters.area ?? ''}
          onChange={(event) => onChange('area', event.target.value || undefined)}
          placeholder="Try Baner or Hinjawadi"
          className={`${controlClassName} placeholder:text-slate-500`}
          autoComplete="off"
        />
      </label>

      <label className="block text-xs font-semibold text-slate-300">
        Media format
        <select value={filters.format_code ?? ''} onChange={(event) => onChange('format_code', (event.target.value as InventoryFilters['format_code']) || undefined)} className={controlClassName}>
          <option value="">All formats</option>
          <option value="FL">Front-lit</option>
          <option value="NL">Non-lit</option>
          <option value="BL">Back-lit</option>
          <option value="LED">Digital LED</option>
        </select>
      </label>

      <label className="block text-xs font-semibold text-slate-300">
        Minimum monthly media rate
        <input type="number" min="1" step="5000" value={filters.min_price ?? ''} onChange={(event) => onChange('min_price', event.target.value ? Number(event.target.value) : undefined)} className={controlClassName} placeholder="Any minimum" />
      </label>

      <label className="block text-xs font-semibold text-slate-300">
        Monthly media rate up to
        <select value={filters.max_price ?? ''} onChange={(event) => onChange('max_price', event.target.value ? Number(event.target.value) : undefined)} className={controlClassName}>
          <option value="">Any rate</option>
          <option value="100000">₹1 lakh</option>
          <option value="250000">₹2.5 lakh</option>
          <option value="500000">₹5 lakh</option>
          <option value="1000000">₹10 lakh</option>
        </select>
      </label>

      <label className="block text-xs font-semibold text-slate-300">
        Campaign starts
        <input type="date" value={filters.start_date ?? ''} onChange={(event) => onChange('start_date', event.target.value || undefined)} className={controlClassName} />
      </label>

      <label className="block text-xs font-semibold text-slate-300">
        Campaign ends
        <input type="date" min={filters.start_date} value={filters.end_date ?? ''} onChange={(event) => onChange('end_date', event.target.value || undefined)} className={controlClassName} />
      </label>

      <label className="flex items-center gap-2 self-end rounded-xl bg-[#1e231e] px-3 py-3 text-sm font-medium text-slate-200">
        <input type="checkbox" checked={Boolean(filters.immediate_only)} onChange={(event) => onChange('immediate_only', event.target.checked || undefined)} className="h-4 w-4 rounded border-slate-300 accent-lime-300" />
        Available now
      </label>
    </div>
  );
}
