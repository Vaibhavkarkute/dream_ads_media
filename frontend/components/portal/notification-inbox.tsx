'use client';

import { useCallback, useEffect, useState } from 'react';
import { Bell, Check, RefreshCw } from 'lucide-react';
import { getMyNotifications, markNotificationRead, type AccountNotifications } from '../../lib/api-client';
import { formatServerDateTime } from '../../lib/server-time';

export function NotificationInbox() {
  const [data, setData] = useState<AccountNotifications>({ unread_count: 0, items: [] });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState<number | null>(null);
  const refresh = useCallback(async (signal?: AbortSignal) => {
    setError('');
    try { setData(await getMyNotifications(signal)); }
    catch (reason) { if (!(reason instanceof DOMException && reason.name === 'AbortError')) setError(reason instanceof Error ? reason.message : 'Notifications could not be loaded.'); }
  }, []);
  useEffect(() => { const controller = new AbortController(); void refresh(controller.signal); return () => controller.abort(); }, [refresh]);

  async function markRead(id: number) {
    setBusy(id); setError('');
    try {
      await markNotificationRead(id);
      setData(current => ({ unread_count: Math.max(0, current.unread_count - 1), items: current.items.map(item => item.id === id ? { ...item, is_read: true } : item) }));
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Notification could not be updated.'); }
    finally { setBusy(null); }
  }

  return <section aria-labelledby="staff-notifications" className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
    <div className="flex flex-wrap items-center justify-between gap-3"><div className="flex items-center gap-2"><Bell size={18} className="text-indigo-700"/><h2 id="staff-notifications" className="text-lg font-extrabold">Notifications & operational updates</h2><span className="rounded-full bg-lime-100 px-2.5 py-1 text-[10px] font-bold">{data.unread_count} unread</span></div><button type="button" onClick={() => void refresh()} className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-slate-300 px-3 text-xs font-bold"><RefreshCw size={13}/>Refresh</button></div>
    <p className="mt-1 text-sm text-slate-500">Campaign requests, customer enquiries, payment review and application issue alerts routed to your account role.</p>
    {error ? <p role="alert" className="mt-3 rounded-lg bg-rose-50 p-3 text-xs text-rose-800">{error}</p> : null}
    <div className="mt-4 grid gap-2 md:grid-cols-2">{data.items.length ? data.items.slice(0, 8).map(item => <article key={item.id} className={`rounded-xl border p-3 ${item.is_read ? 'border-slate-200 bg-white' : 'border-indigo-200 bg-indigo-50/60'}`}><div className="flex items-start justify-between gap-3"><div><p className="text-[10px] font-bold uppercase tracking-wide text-indigo-800">{item.event_type.replaceAll('_', ' ')}</p><h3 className="mt-1 text-sm font-bold">{item.title}</h3><p className="mt-1 text-xs leading-5 text-slate-600">{item.body}</p><p className="mt-2 text-[10px] text-slate-400">{formatServerDateTime(item.created_at)}</p></div>{!item.is_read ? <button type="button" disabled={busy === item.id} onClick={() => void markRead(item.id)} aria-label="Mark notification read" className="inline-flex min-h-8 shrink-0 items-center gap-1 rounded-md border border-indigo-200 bg-white px-2 text-[10px] font-bold text-indigo-900 disabled:opacity-50"><Check size={12}/>Read</button> : null}</div></article>) : <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500 md:col-span-2">No operational notifications yet. New enquiries and customer actions routed to your role will appear here.</p>}</div>
  </section>;
}
