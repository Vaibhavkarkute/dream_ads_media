import Link from "next/link";
import { Clock3 } from "lucide-react";

export default function PendingApprovalPage() {
  return (
    <main className="grid min-h-screen place-items-center bg-[#0b1117] px-5 text-slate-100">
      <section className="max-w-lg rounded-3xl border border-white/10 bg-[#111a23] p-8 text-center shadow-2xl sm:p-10">
        <div className="mx-auto mb-5 grid h-14 w-14 place-items-center rounded-2xl bg-amber-400/10 text-amber-300"><Clock3 size={26} /></div>
        <h1 className="text-2xl font-semibold">Partner verification in progress</h1>
        <p className="mt-3 text-sm leading-6 text-slate-400">Vendor workspace access is enabled after the media permit and business details are reviewed by our compliance team.</p>
        <Link href="/auth/signin?portal=vendor" className="mt-7 inline-flex rounded-xl bg-amber-400 px-5 py-3 text-sm font-bold text-slate-950">Return to sign in</Link>
      </section>
    </main>
  );
}
