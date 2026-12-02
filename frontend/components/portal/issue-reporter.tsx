'use client';

import { type FormEvent, useState } from 'react';
import { Bug } from 'lucide-react';

export function IssueReporter({ className = '' }: { className?: string }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [severity, setSeverity] = useState('medium');
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setStatus('');
    try {
      const response = await fetch('/api/backend/developer/issues', {
        method: 'POST', credentials: 'include', headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, description, severity, page_url: window.location.pathname }),
      });
      const result = await response.json().catch(() => null);
      if (!response.ok) throw new Error(result?.detail || `Could not send issue report (${response.status}).`);
      setStatus(`Report ${result.issue_code} was sent to the troubleshooting queue.`); setTitle(''); setDescription(''); setOpen(false);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Issue report could not be sent.'); }
    finally { setBusy(false); }
  }
  return <div className={className}>
    <button type="button" onClick={() => { setOpen(value => !value); setError(''); }} className="mt-4 inline-flex min-h-10 items-center gap-2 rounded-lg border border-slate-300 px-4 text-xs font-bold text-slate-800 hover:bg-slate-50"><Bug size={15} />Report a technical issue</button>
    {status && <p role="status" className="mt-3 rounded-lg bg-emerald-50 p-3 text-xs text-emerald-900">{status}</p>}
    {error && <p role="alert" className="mt-3 rounded-lg bg-rose-50 p-3 text-xs text-rose-800">{error}</p>}
    {open && <form onSubmit={submit} className="mt-3 grid gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3"><input className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="Issue title" required minLength={4} maxLength={180} value={title} onChange={event => setTitle(event.target.value)} /><textarea className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" placeholder="What happened? Add steps to reproduce if possible." required minLength={10} rows={3} value={description} onChange={event => setDescription(event.target.value)} /><div className="flex flex-wrap items-center gap-2"><select aria-label="Issue severity" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs" value={severity} onChange={event => setSeverity(event.target.value)}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option><option value="critical">Critical</option></select><button disabled={busy} className="rounded-lg bg-slate-950 px-4 py-2 text-xs font-bold text-white disabled:opacity-50">{busy ? 'Sending…' : 'Send report'}</button></div><p className="text-[11px] text-slate-500">The current page is attached. Do not include passwords or payment card details.</p></form>}
  </div>;
}
