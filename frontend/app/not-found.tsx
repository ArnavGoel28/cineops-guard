import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto max-w-lg px-5 py-24">
      <p className="font-mono text-muted">404</p>
      <h1 className="mt-2">There is no page here</h1>
      <p className="mt-3 text-muted">The scene or page may have been archived, or the address may be mistyped.</p>
      <p className="mt-6"><Link className="link" href="/schedule">Go to the schedule</Link></p>
    </main>
  );
}
