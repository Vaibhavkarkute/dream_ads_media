'use client';

import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { Activity, ArrowLeft, CheckCircle2, CircleAlert, Clock3, Database, LogOut, RefreshCw, Server } from 'lucide-react';
import { ApiError, getOwnerMonitoring, type OwnerMonitoringSnapshot } from '../../lib/api-client';
import { formatServerDateTime } from '../../lib/server-time';

const number = new Intl.NumberFormat('en-IN');
const duration = (seconds: number) => {
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return [days ? `${days}d` : '', hours ? `${hours}h` : '', `${minutes}m`].filter(Boolean).join(' ');
};

function StatusBadge({ status }: { status: string }) {
  const code = Number(status);
  const healthy = ['healthy', 'ready', 'available'].includes(status) || (Number.isInteger(code) && code >= 200 && code < 400);
  return <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-bold ${healthy ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'}`}><span className={`h-1.5 w-1.5 rounded-full ${healthy ? 'bg-emerald-500' : 'bg-rose-500'}`} />{status.replace('_', ' ')}</span>;
}

export function OwnerMonitoring() {
  const [snapshot, setSnapshot] = useState<OwnerMonitoringSnapshot | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setError('');
    try { setSnapshot(await getOwnerMonitoring(signal)); }
    catch (reason) {
      if (reason instanceof DOMException && reason.name === 'AbortError') return;
      setError(reason instanceof ApiError && reason.status === 403 ? 'Your account does not have permission to view operations monitoring.' : reason instanceof Error ? reason.message : 'Monitoring data could not be loaded.');
    } finally { if (!signal?.aborted) setLoading(false); }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    const timer = window.setInterval(() => { void refresh(); }, 30_000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [refresh]);

  async function signOut() {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' }).catch(() => undefined);
    window.location.assign('/auth/signin?portal=admin');
  }

  const metrics = snapshot?.http_metrics;
  const cards = [
    { label: 'Requests observed', value: metrics ? number.format(metrics.requests_total) : '—', hint: 'Since this process started', icon: Activity },
    { label: 'Server errors', value: metrics ? number.format(metrics.requests_5xx) : '—', hint: 'HTTP responses 500–599', icon: CircleAlert },
    { label: 'Average latency', value: metrics?.average_latency_ms == null ? '—' : `${metrics.average_latency_ms} ms`, hint: 'Per process', icon: Clock3 },
    { label: 'Process uptime', value: snapshot ? duration(snapshot.application.uptime_seconds) : '—', hint: snapshot ? `Version ${snapshot.application.version}` : 'Waiting for status', icon: Server },
  ];

  return <main className="min-h-screen bg-slate-100 px-4 py-7 text-slate-900 sm:px-8">
    <div className="mx-auto max-w-7xl">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div><Link href="/owner-admin-portal" className="inline-flex items-center gap-2 text-sm font-semibold text-slate-500 hover:text-slate-900"><ArrowLeft size={16} />Back to owner dashboard</Link><p className="mt-5 text-xs font-bold uppercase tracking-[.18em] text-amber-700">Owner operations</p><h1 className="mt-2 text-3xl font-bold tracking-tight">Application monitoring</h1><p className="mt-2 text-sm text-slate-500">Service health, database readiness and request metrics.</p></div>
        <div className="flex gap-2"><button onClick={() => void refresh()} disabled={loading} className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-bold hover:bg-slate-50 disabled:opacity-60"><RefreshCw size={16} className={loading ? 'animate-spin' : ''} />Refresh</button><button onClick={() => void signOut()} className="inline-flex items-center gap-2 rounded-xl bg-slate-950 px-4 py-2.5 text-sm font-bold text-white"><LogOut size={15} />Sign out</button></div>
      </div>

      {error ? <div role="alert" className="mt-6 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">{error}</div> : null}
      <section className="mt-7 grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Application metrics">
        {cards.map(({ label, value, hint, icon: Icon }) => <article key={label} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="flex items-center justify-between"><p className="text-sm font-semibold text-slate-500">{label}</p><Icon size={18} className="text-slate-400" /></div><p className="mt-5 text-3xl font-bold tracking-tight">{value}</p><p className="mt-2 text-xs text-slate-500">{hint}</p></article>)}
      </section>

      <section className="mt-5 grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(320px,.8fr)]">
        <article className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><div className="flex items-center gap-2"><CheckCircle2 size={19} className="text-emerald-600" /><h2 className="font-bold">Service checks</h2></div><p className="mt-1 text-sm text-slate-500">Current process status as of {formatServerDateTime(snapshot?.observed_at, '—')}.</p>
          <div className="mt-5 divide-y divide-slate-100">{[
            ['Application', snapshot?.application.status ?? 'unknown'],
            ['Liveness', snapshot?.checks.liveness.status ?? 'unknown'],
            ['Readiness', snapshot?.checks.readiness.status ?? 'unknown'],
            ['Database', snapshot?.checks.database.status ?? 'unknown'],
          ].map(([label, status]) => <div key={label} className="flex items-center justify-between py-3"><span className="inline-flex items-center gap-2 text-sm font-medium"><Database size={15} className="text-slate-400" />{label}</span><StatusBadge status={status} /></div>)}</div>
          <p className="mt-3 text-xs text-slate-500">Database probe latency: {snapshot ? `${snapshot.checks.database.latency_ms} ms` : '—'} · Approx. p95: {metrics?.approximate_p95_latency_ms == null ? 'Not available' : `${metrics.approximate_p95_latency_ms} ms`}</p>
        </article>
        <article className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6"><h2 className="font-bold">HTTP response counts</h2><p className="mt-1 text-sm text-slate-500">Breakdown by method and status.</p>
          {metrics?.requests_by_method_status.length ? <div className="mt-4 max-h-72 overflow-auto"><table className="w-full text-left text-sm"><thead className="sticky top-0 bg-white text-xs uppercase tracking-wide text-slate-400"><tr><th className="py-2 font-semibold">Method</th><th className="py-2 font-semibold">Status</th><th className="py-2 text-right font-semibold">Count</th></tr></thead><tbody className="divide-y divide-slate-100">{metrics.requests_by_method_status.map((row) => <tr key={`${row.method}-${row.status}`}><td className="py-2.5 font-medium">{row.method}</td><td className="py-2.5"><StatusBadge status={String(row.status)} /></td><td className="py-2.5 text-right tabular-nums">{number.format(row.count)}</td></tr>)}</tbody></table></div> : <p className="mt-5 rounded-xl bg-slate-50 p-4 text-sm text-slate-500">No completed requests have been recorded in this process yet.</p>}
        </article>
      </section>
      <p className="mt-5 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs leading-5 text-amber-950">Metrics are held in this backend process memory. They reset when it restarts and are not aggregated across workers. Connect a shared monitoring backend for durable, multi-instance alerting.</p>
    </div>
  </main>;
}
