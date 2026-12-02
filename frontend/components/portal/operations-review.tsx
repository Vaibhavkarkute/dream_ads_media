'use client';

import { useEffect, useState } from 'react';
import { Camera, MessageSquareWarning, Star } from 'lucide-react';
import { ApiError, decideProof, getModerationReviews, getPendingProofs, moderateReview, type BookingReviewRecord, type PendingProof } from '../../lib/api-client';
import { formatServerDateTime } from '../../lib/server-time';

const message = (reason: unknown, fallback: string) => reason instanceof ApiError || reason instanceof Error ? reason.message : fallback;

/** Verify vendor proof-of-display uploads; approval marks the execution admin-verified. */
export function ProofReviewQueue() {
  const [proofs, setProofs] = useState<PendingProof[]>([]);
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(0);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function load(signal?: AbortSignal) {
    try { const rows = await getPendingProofs(signal); setProofs(Array.isArray(rows) ? rows : []); }
    catch (reason) { if (!signal?.aborted) setError(message(reason, 'Proof queue could not be loaded.')); }
  }
  useEffect(() => { const controller = new AbortController(); void load(controller.signal); return () => controller.abort(); }, []);

  async function decide(proof: PendingProof, decision: 'APPROVED' | 'REJECTED') {
    setError(''); setNotice(''); setBusy(proof.proof_id);
    try {
      const result = await decideProof(proof.proof_id, decision, notes[proof.proof_id] ?? '');
      setNotice(decision === 'APPROVED' ? `${result.booking_code}: proof verified.` : `${result.booking_code}: proof rejected; the vendor was asked to re-upload.`);
      await load();
    } catch (reason) { setError(message(reason, 'Proof decision failed.')); }
    finally { setBusy(0); }
  }

  return <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6" aria-labelledby="proof-review">
    <div className="flex items-center gap-2"><Camera size={18} className="text-indigo-700" /><h2 id="proof-review" className="text-lg font-extrabold">Proof of display review</h2></div>
    <p className="mt-1 text-sm text-slate-500">Check each photo against the booked placement and campaign dates. Rejections need a note for the vendor.</p>
    {error ? <p role="alert" className="mt-3 text-sm text-rose-700">{error}</p> : null}
    {notice ? <p role="status" className="mt-3 text-sm font-semibold text-emerald-800">{notice}</p> : null}
    <div className="mt-4 grid gap-3 md:grid-cols-2">{proofs.map(proof => <article key={proof.proof_id} className="rounded-xl border border-slate-200 p-4">
      <p className="font-extrabold">{proof.booking_code} · {proof.asset_code}</p>
      <p className="mt-1 text-xs text-slate-500">{proof.placement} · {proof.vendor} · {proof.campaign_period.start} – {proof.campaign_period.end}</p>
      <p className="mt-1 text-xs text-slate-500">Captured {formatServerDateTime(proof.captured_at)}{proof.gps.lat != null ? ` · GPS ${proof.gps.lat.toFixed(5)}, ${proof.gps.lng?.toFixed(5)}` : ''}</p>
      {proof.photo_url ? <a href={proof.photo_url} target="_blank" rel="noreferrer" className="mt-2 inline-block text-xs font-bold text-indigo-800 underline">Open photo</a> : <p className="mt-2 text-xs text-amber-800">Photo preview needs private storage access.</p>}
      <input value={notes[proof.proof_id] ?? ''} onChange={event => setNotes({ ...notes, [proof.proof_id]: event.target.value.slice(0, 1000) })} placeholder="Note to vendor (required to reject)" className="mt-3 block min-h-10 w-full rounded-lg border border-slate-300 px-3 text-sm" />
      <div className="mt-3 flex gap-2"><button type="button" disabled={busy === proof.proof_id} onClick={() => void decide(proof, 'APPROVED')} className="min-h-10 rounded-lg bg-emerald-700 px-4 text-xs font-bold text-white disabled:opacity-50">Approve</button><button type="button" disabled={busy === proof.proof_id} onClick={() => void decide(proof, 'REJECTED')} className="min-h-10 rounded-lg border border-rose-300 px-4 text-xs font-bold text-rose-800 disabled:opacity-50">Reject</button></div>
    </article>)}{!proofs.length ? <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600 md:col-span-2">No proofs are waiting for review.</p> : null}</div>
  </section>;
}

/** Hide or republish customer reviews; hiding records the reason. */
export function ReviewModerationQueue() {
  const [reviews, setReviews] = useState<BookingReviewRecord[]>([]);
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [error, setError] = useState('');

  async function load(signal?: AbortSignal) {
    try { const rows = await getModerationReviews(signal); setReviews(Array.isArray(rows) ? rows : []); }
    catch (reason) { if (!signal?.aborted) setError(message(reason, 'Reviews could not be loaded.')); }
  }
  useEffect(() => { const controller = new AbortController(); void load(controller.signal); return () => controller.abort(); }, []);

  async function moderate(review: BookingReviewRecord, status: 'Published' | 'Hidden') {
    setError('');
    try { await moderateReview(review.review_id, status, notes[review.review_id] ?? ''); await load(); }
    catch (reason) { setError(message(reason, 'Moderation failed.')); }
  }

  return <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6" aria-labelledby="review-moderation">
    <div className="flex items-center gap-2"><MessageSquareWarning size={18} className="text-indigo-700" /><h2 id="review-moderation" className="text-lg font-extrabold">Review moderation</h2></div>
    <p className="mt-1 text-sm text-slate-500">Reviews from completed bookings publish immediately. Hide ones that contain personal data or abuse, and record why.</p>
    {error ? <p role="alert" className="mt-3 text-sm text-rose-700">{error}</p> : null}
    <div className="mt-4 grid gap-3">{reviews.map(review => <article key={review.review_id} className={`rounded-xl border p-4 ${review.status === 'Hidden' ? 'border-slate-200 bg-slate-50' : 'border-slate-200'}`}>
      <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="flex items-center gap-1 font-extrabold">{Array.from({ length: review.rating }, (_, index) => <Star key={index} size={13} className="fill-amber-400 text-amber-400" />)}<span className="ml-2">{review.title}</span></p><p className="mt-1 text-xs text-slate-500">{review.customer_name} · {review.asset_title} · {review.area}</p></div><span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold">{review.status}</span></div>
      <p className="mt-2 text-sm text-slate-700">{review.comment}</p>
      {review.moderation_note ? <p className="mt-2 text-xs text-slate-500">Moderation note: {review.moderation_note}</p> : null}
      <div className="mt-3 flex flex-wrap gap-2"><input value={notes[review.review_id] ?? ''} onChange={event => setNotes({ ...notes, [review.review_id]: event.target.value.slice(0, 1000) })} placeholder="Reason (required to hide)" className="min-h-10 flex-1 rounded-lg border border-slate-300 px-3 text-sm" />
        {review.status === 'Hidden' ? <button type="button" onClick={() => void moderate(review, 'Published')} className="min-h-10 rounded-lg bg-slate-950 px-4 text-xs font-bold text-white">Republish</button> : <button type="button" onClick={() => void moderate(review, 'Hidden')} className="min-h-10 rounded-lg border border-rose-300 px-4 text-xs font-bold text-rose-800">Hide</button>}</div>
    </article>)}{!reviews.length ? <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No reviews yet.</p> : null}</div>
  </section>;
}
