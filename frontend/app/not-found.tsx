import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto max-w-lg px-5 py-24">
      <p className="slate-type text-muted">404</p>
      <h1 className="mt-2">Cut. No page here</h1>
      <p className="mt-3 text-muted">It may have been archived, or the address is mistyped.</p>
      <p className="mt-6"><Link className="link" href="/schedule">Back to the stripboard</Link></p>
    </main>
  );
}
