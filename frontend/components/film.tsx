import Link from "next/link";
import type { ReactNode } from "react";
import { named, plain, statusOf, type Line, type Scene } from "@/lib/api";
import { StatusText } from "./ui";

type Paper = "int-day" | "ext-day" | "int-night" | "ext-night" | "dawn";
export const PAPER: Record<Paper, [string, string]> = {
  "int-day": ["Int day", "bg-int-day"], "ext-day": ["Ext day", "bg-ext-day"], "int-night": ["Int night", "bg-int-night"],
  "ext-night": ["Ext night", "bg-ext-night"], dawn: ["Dawn or dusk", "bg-dawn"],
};

/** The strip colour a stripboard uses for this slugline. One without a time of day stays white. */
export function paperOf(header: string): Paper {
  const time = header.split(/\s[-–—]+\s/).slice(1).join(" ");
  if (/dawn|dusk|sunrise|sunset|magic/i.test(time)) return "dawn";
  const night = /night|evening/i.test(time);
  if (/ext\b/i.test(header.split(/\s/)[0])) return night ? "ext-night" : "ext-day";
  return night ? "int-night" : "int-day";
}

/** "SCENE 12A" and "SC-12A" are lettered "12A" on a strip or slate. */
export const sceneNo = (number: string) => number.replace(/^sc(ene)?[\s.:-]*/i, "") || number;

/** The API's violation sentences as the short labels a call sheet has room for. An unknown sentence is shown whole. */
export function needs(violations: string[]): string[] {
  return violations.flatMap((v) => {
    const wind = v.match(/^Forecast wind (\S+) km\/h exceeds the (\S+) km\/h/);
    const signoffs = v.match(/^Only (\d+) of (\d+)/);
    const equipment = v.match(/^Missing required equipment: (.+?)\.?$/);
    if (wind) return `Wind ${wind[1]} / ${wind[2]} km/h`;
    if (signoffs) return `Sign-offs ${signoffs[1]} / ${signoffs[2]}`;
    if (equipment) return equipment[1].split(", ").map(named);
    if (v.startsWith("No stunt coordinator")) return "Stunt coordinator";
    if (v.startsWith("No on-set medic")) return "Medic";
    if (v.startsWith("No wind forecast")) return "Wind forecast";
    if (v.startsWith("No safety rule")) return "Safety rule";
    return v;
  });
}

export function Mark() {
  return (
    <span className="flex size-9 shrink-0 flex-col overflow-hidden rounded-sm bg-accent" aria-hidden>
      <span className="clapper h-2 [--stripe:0.4rem]" /><span className="slate-type grid grow place-items-center text-lg text-on-accent">CG</span>
    </span>
  );
}

export function Strip({ scene }: { scene: Scene }) {
  const [paper, colour] = PAPER[paperOf(scene.header)];
  const missing = needs(scene.latest_violations);
  return (
    <li className={`relative grid grid-cols-[3.25rem_1fr_auto] items-center gap-x-3 border-b border-ink/25 px-3 py-2.5 text-ink last:border-b-0 hover:brightness-95 sm:grid-cols-[4.5rem_1fr_9rem_7rem] sm:px-4 ${colour}`}>
      <Link href={`/scenes/${scene.id}`} aria-label={scene.scene_number} className="slate-type text-3xl outline-offset-4 after:absolute after:inset-0 focus-visible:outline-ink sm:text-4xl">{sceneNo(scene.scene_number)}</Link>
      <div className="min-w-0">
        <p className="slate-type text-lg sm:text-xl">{scene.header || scene.location || "No slugline"}</p>
        <p className="sr-only">{paper}</p>
        {missing.length > 0 && <p className="mt-1 text-sm font-medium"><span className="sr-only">Still needs </span>{missing.join(" · ")}</p>}
      </div>
      <p className="hidden text-sm sm:block">{scene.stunt_type === "none" ? "" : named(scene.stunt_type)}</p>
      <div className="justify-self-end"><StatusText status={statusOf(scene)} /></div>
    </li>
  );
}

export function Strips({ scenes }: { scenes: Scene[] }) {
  return <ul className="overflow-hidden rounded-sm border border-ink/25">{scenes.map((s) => <Strip key={s.id} scene={s} />)}</ul>;
}

export function StripKey() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-sm text-muted" aria-label="Strip colours">
      {Object.values(PAPER).map(([name, colour]) => <li key={name} className="flex items-center gap-1.5"><span className={`h-3 w-5 border border-control ${colour}`} />{name}</li>)}
    </ul>
  );
}

/** A ruled box of short facts, as printed at the top of a call sheet. */
export function Facts({ items, className = "" }: { items: [string, ReactNode][]; className?: string }) {
  return (
    <dl className={`grid grid-cols-2 gap-px bg-line sm:grid-flow-col sm:auto-cols-fr sm:grid-cols-none ${className}`}>
      {items.map(([label, value]) => (
        <div key={label} className="bg-surface px-4 py-3 last:odd:max-sm:col-span-2"><dt className="text-sm text-muted">{label}</dt><dd className="slate-type mt-1 text-2xl">{value}</dd></div>
      ))}
    </dl>
  );
}

export function Slate({ number, title, facts, status, as: Title = "h1" }: {
  number: string; title: string; facts: [string, ReactNode][]; status: ReactNode; as?: "h1" | "p";
}) {
  return (
    <div className="overflow-hidden rounded-sm bg-ink text-white ring-1 ring-line">
      <div className="clapper h-5" aria-hidden />
      <div className="grid grid-cols-[auto_1fr] items-end gap-x-5 gap-y-4 p-4 sm:grid-cols-[auto_1fr_auto] sm:p-6">
        <p><span className="block text-sm text-white/75">Scene</span><span className="slate-type text-6xl sm:text-8xl">{sceneNo(number)}</span></p>
        <Title className="slate-type min-w-0 text-2xl sm:text-4xl">{title}</Title>
        <div className="col-span-2 text-2xl sm:col-span-1 sm:text-3xl" aria-live="polite">{status}</div>
      </div>
      <dl className={`grid gap-px border-t border-white/25 bg-white/25 sm:grid-flow-col sm:auto-cols-auto ${facts.length > 2 ? "grid-cols-2" : ""} sm:grid-cols-none`}>
        {facts.map(([label, value]) => (
          <div key={label} className="bg-ink px-4 py-2.5 sm:px-6"><dt className="text-sm text-white/75">{label}</dt><dd className="font-medium">{value}</dd></div>
        ))}
      </dl>
    </div>
  );
}

/** Dialogue on a script page. The reader's own part is marked the way actors mark it, with a highlighter. */
export function Screenplay({ scene, mine }: { scene: Scene; mine?: string }) {
  return (
    <article className="rounded-sm border border-line bg-int-day px-5 py-8 font-script text-ink sm:px-12 sm:py-10">
      <p className="mb-5 flex justify-between gap-4 font-bold uppercase"><span>{sceneNo(scene.scene_number)}</span><span className="grow">{scene.header}</span><span className="hidden sm:inline" aria-hidden>{sceneNo(scene.scene_number)}</span></p>
      {scene.description && <p className="mb-5 max-w-[60ch]">{scene.description}</p>}
      {scene.dialogue_script.map((line: Line, i) => line.speaker?.toUpperCase() === "ACTION" ? <p key={i} className="mb-5 max-w-[60ch]">{line.text}</p> : (
        <div key={i} className="mx-auto mb-5 max-w-[36ch]">
          <p className="pl-[30%] uppercase">{line.speaker}</p>
          {line.pause_hint && <p className="pl-[18%]">({line.pause_hint})</p>}
          <p>{mine && line.speaker?.toUpperCase() === mine.toUpperCase() ? <mark className="box-decoration-clone bg-ext-day px-0.5 text-ink">{line.text}</mark> : line.text}</p>
        </div>
      ))}
      {scene.dialogue_script.length === 0 && <p>No dialogue.</p>}
    </article>
  );
}

export const stuntName = (type: string) => (type === "none" ? "No stunt" : named(plain(type)));
