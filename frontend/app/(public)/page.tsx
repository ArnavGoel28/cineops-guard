import Link from "next/link";
import { CheckDemo } from "@/components/CheckDemo";

const BLOCKED_REASONS: [string, string][] = [
  ["Something is missing", "No medic, too few sign-offs, or equipment nobody has confirmed."],
  ["Something is unknown", "A blank wind forecast or a stunt type without a rule blocks the scene. Blank never counts as fine."],
  ["Something has changed", "Edit a safety fact or the rule itself and the old approval lapses until the scene is checked again."],
];

export default function Landing() {
  return (
    <>
      <section className="grid gap-8 py-12 sm:py-16 lg:grid-cols-[5fr_7fr] lg:items-center lg:gap-14">
        <div>
          <h1 className="text-[2.25rem] leading-[1.05] sm:text-[3rem]">Know which stunts are cleared before call time.</h1>
          <p className="mt-5 max-w-prose text-lg text-muted">
            CineOps Guard checks every scene on your shooting schedule against your written safety rules, and tells you exactly what is
            missing.
          </p>
          <p className="mt-7">
            <Link href="/login" className="inline-flex min-h-11 items-center rounded-sm bg-fg px-5 font-medium text-bg hover:bg-fg/85">Sign in</Link>
          </p>
          <p className="mt-3 text-sm text-muted">Accounts are created by your production&apos;s admin.</p>
        </div>
        <CheckDemo />
      </section>

      <section className="border-t border-line py-12">
        <h2 className="text-2xl">Why a scene gets blocked</h2>
        <dl className="mt-6 max-w-4xl">
          {BLOCKED_REASONS.map(([term, detail]) => (
            <div key={term} className="grid gap-1 border-b border-line py-4 sm:grid-cols-[16rem_1fr] sm:gap-6">
              <dt className="font-semibold">{term}</dt><dd className="text-muted">{detail}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-6 max-w-prose">
          A safety lead can override a blocked scene, with a written reason. Their name, the reason and the original violations stay on the record.
        </p>
      </section>

      <section className="border-t border-line py-12">
        <h2 className="text-2xl">The rest of the shoot</h2>
        <div className="mt-6 max-w-prose space-y-4 text-muted">
          <p><strong className="text-fg">Before the day,</strong> upload the screenplay and review the scenes it proposes. Sketch storyboard panels, try reference music, and let actors run lines with a scene partner that speaks.</p>
          <p><strong className="text-fg">After the day,</strong> upload takes to get a transcript, captions, and moments where a hazard may be visible or the delivery strays from the script.</p>
          <p>Those tools use Google Gemini, so people review what they produce. Gemini has no say in whether a scene is approved: that is a comparison of recorded facts with your rule.</p>
        </div>
      </section>
    </>
  );
}
