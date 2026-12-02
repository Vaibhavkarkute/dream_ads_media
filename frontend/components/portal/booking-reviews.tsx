'use client';

import { useEffect, useState } from 'react';
import { MessageCircleReply, Star } from 'lucide-react';
import { ApiError, getVendorReviews, replyToReview, submitBookingReview, type BookingReviewRecord } from '../../lib/api-client';

const message = (reason: unknown, fallback: string) => reason instanceof ApiError || reason instanceof Error ? reason.message : fallback;

function Stars({ value }: { value: number }) {
  return <span className="inline-flex" aria-label={`${value} out of 5`}>{Array.from({ length: 5 }, (_, index) => <Star key={index} size={13} className={index < value ? 'fill-amber-400 text-amber-400' : 'text-slate-300'} />)}</span>;
}

/** Vendor view of reviews on their placements, with a one-time public reply. */
export function VendorReviews() {
  const [reviews, setReviews] = useState<BookingReviewRecord[]>([]);
  const [drafts, setDrafts] = useState<Record<number, string>>({});
  const [error, setError] = useState('');

  async function load(signal?: AbortSignal) {
    try { const rows = await getVendorReviews(signal); setReviews(Array.isArray(rows) ? rows : []); }
    catch (reason) { if (!signal?.aborted) setError(message(reason, 'Reviews could not be loaded.')); }
  }
  useEffect(() => { const controller = new AbortController(); void load(controller.signal); return () => controller.abort(); }, []);

  async function reply(review: BookingReviewRecord) {
    setError('');
    try { await replyToReview(review.review_id, (drafts[review.review_id] ?? '').trim()); await load(); }
    catch (reason) { setError(message(reason, 'Reply could not be posted.')); }
  }

  return <section className="mt-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6" aria-labelledby="vendor-reviews">
    <div className="flex items-center gap-2"><MessageCircleReply size={18} className="text-indigo-700" /><h2 id="vendor-reviews" className="text-lg font-extrabold">Customer reviews of your placements</h2></div>
    <p className="mt-1 text-sm text-slate-500">Verified reviews from completed campaigns. You can post one public reply per review.</p>
    {error ? <p role="alert" className="mt-3 text-sm text-rose-700">{error}</p> : null}
    <div className="mt-4 grid gap-3">{reviews.map(review => <article key={review.review_id} className="rounded-xl border border-slate-200 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2"><p className="font-bold">{review.title}</p><Stars value={review.rating} /></div>
      <p className="mt-1 text-xs text-slate-500">{review.customer_name} · {review.asset_title} · visibility {review.visibility_rating}/5 · mounting {review.mounting_quality_rating}/5</p>
      <p className="mt-2 text-sm text-slate-700">{review.comment}</p>
      {review.vendor_reply ? <p className="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-700"><strong>Your reply:</strong> {review.vendor_reply}</p> : <div className="mt-3 flex flex-wrap gap-2"><input value={drafts[review.review_id] ?? ''} onChange={event => setDrafts({ ...drafts, [review.review_id]: event.target.value.slice(0, 1000) })} placeholder="Write a public reply" className="min-h-10 flex-1 rounded-lg border border-slate-300 px-3 text-sm" /><button type="button" disabled={(drafts[review.review_id] ?? '').trim().length < 5} onClick={() => void reply(review)} className="min-h-10 rounded-lg bg-slate-950 px-4 text-xs font-bold text-white disabled:opacity-50">Post reply</button></div>}
    </article>)}{!reviews.length ? <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600">No reviews yet. Customers can review a placement after their campaign completes.</p> : null}</div>
  </section>;
}

/** Customer review form for a completed booking (one review per booking). */
export function BookingReviewForm({ bookingCode }: { bookingCode: string }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ rating: 5, visibility_rating: 5, mounting_quality_rating: 5, title: '', comment: '' });
  const [state, setState] = useState<'idle' | 'busy' | 'done'>('idle');
  const [error, setError] = useState('');

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setState('busy');
    try { await submitBookingReview(bookingCode, { ...form, title: form.title.trim(), comment: form.comment.trim() }); setState('done'); }
    catch (reason) { setError(message(reason, 'Review could not be submitted.')); setState('idle'); }
  }

  if (state === 'done') return <p role="status" className="mt-3 rounded-lg bg-emerald-50 p-3 text-xs font-semibold text-emerald-900">Thank you. Your review is published on the marketplace.</p>;
  if (!open) return <button type="button" onClick={() => setOpen(true)} className="mt-3 rounded-lg border border-slate-300 px-3 py-2 text-xs font-bold text-indigo-900">Review this placement</button>;
  const select = (key: 'rating' | 'visibility_rating' | 'mounting_quality_rating', label: string) => <label className="text-xs font-semibold text-slate-600">{label}<select value={form[key]} onChange={event => setForm({ ...form, [key]: Number(event.target.value) })} className="mt-1 block rounded-lg border border-slate-300 px-2 py-1.5 text-sm">{[5, 4, 3, 2, 1].map(value => <option key={value} value={value}>{value} / 5</option>)}</select></label>;
  return <form onSubmit={submit} className="mt-3 grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
    <div className="flex flex-wrap gap-3">{select('rating', 'Overall')}{select('visibility_rating', 'Visibility')}{select('mounting_quality_rating', 'Mounting quality')}</div>
    <input required minLength={3} maxLength={120} value={form.title} onChange={event => setForm({ ...form, title: event.target.value })} placeholder="Headline" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
    <textarea required minLength={10} maxLength={2000} value={form.comment} onChange={event => setForm({ ...form, comment: event.target.value })} placeholder="How did the placement perform?" rows={3} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
    {error ? <p role="alert" className="text-sm text-rose-700">{error}</p> : null}
    <button disabled={state === 'busy'} className="justify-self-start rounded-lg bg-slate-950 px-4 py-2 text-xs font-bold text-white disabled:opacity-50">{state === 'busy' ? 'Submitting…' : 'Publish review'}</button>
  </form>;
}
