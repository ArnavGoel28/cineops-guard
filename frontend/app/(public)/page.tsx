import Link from "next/link";
import { CheckDemo } from "@/components/CheckDemo";

const PARTS: [string, string, string][] = [
  ["Script", "Break a screenplay into scenes.", "bg-int-day"],
  ["Board", "See every shoot day, and what is not cleared.", "bg-ext-day"],
  ["Rehearse", "Run lines with a partner that answers aloud.", "bg-int-night"],
  ["Dailies", "Get a transcript and the moments to look at twice.", "bg-ext-night"],
];

export default function Landing() {
  return (
    <>
      <section className="grid gap-8 py-10 sm:py-14 lg:grid-cols-[4fr_7fr] lg:items-center lg:gap-14">
        <div>
          <h1 className="text-6xl sm:text-8xl lg:text-7xl xl:text-8xl">Cleared before call time.</h1>
          <p className="mt-5 max-w-[34ch] text-lg text-muted">Every stunt on your board, checked against your own safety rules.</p>
          <Link href="/login" className="mt-7 inline-flex min-h-12 items-center rounded-sm bg-accent px-6 text-lg font-medium text-on-accent hover:bg-accent/85">Sign in</Link>
        </div>
        <CheckDemo />
      </section>
      <section aria-label="What it covers" className="pt-4">
        <ul className="overflow-hidden rounded-sm border border-ink/25">
          {PARTS.map(([name, line, paper]) => (
            <li key={name} className={`grid items-baseline gap-x-8 border-b border-ink/25 px-4 py-4 text-ink last:border-b-0 sm:grid-cols-[14rem_1fr] sm:px-6 ${paper}`}>
              <h2 className="slate-type text-4xl sm:text-5xl">{name}</h2><p className="text-lg">{line}</p>
            </li>
          ))}
        </ul>
        <p className="mt-5 text-muted">AI reads and drafts. Your rules decide what is cleared, and only a safety lead can override them.</p>
      </section>
    </>
  );
}
