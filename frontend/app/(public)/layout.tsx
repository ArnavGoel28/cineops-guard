import Link from "next/link";
import { Mark } from "@/components/film";

export default function PublicLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
          <Link href="/" className="flex items-center gap-2.5"><Mark /><span className="slate-type text-xl">CineOps Guard</span></Link>
          <Link href="/login" className="link py-1.5">Sign in</Link>
        </div>
      </header>
      <main className="mx-auto w-full max-w-7xl grow px-5 sm:px-8">{children}</main>
      <footer className="mt-20 border-t border-line">
        <div className="mx-auto flex max-w-7xl flex-wrap gap-x-6 gap-y-2 px-5 py-6 text-sm text-muted sm:px-8">
          <span>CineOps Guard</span>
          <Link className="link" href="/terms">Terms</Link>
          <Link className="link" href="/privacy">Privacy</Link>
        </div>
      </footer>
    </div>
  );
}
