"use client";

import { useState } from "react";
import { Checkbox, StatusText } from "./ui";

/** The landing page example. It mirrors the default high_fall rule; real checks only ever run on the server. */
export function CheckDemo() {
  const [wind, setWind] = useState(31);
  const [signoffs, setSignoffs] = useState(2);
  const [medic, setMedic] = useState(true);
  const [harness, setHarness] = useState(false);
  const problems = [
    !medic && "No on-set medic confirmed.",
    wind > 25 && `Forecast wind ${wind} km/h exceeds the 25 km/h limit for high fall.`,
    signoffs < 2 && `Only ${signoffs} of 2 required crew sign-offs.`,
    !harness && "Missing required equipment: safety harness.",
  ].filter(Boolean);

  return (
    <section aria-label="Example safety check" className="border border-line bg-surface">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 border-b border-line px-4 py-3 sm:px-5">
        <p><span className="font-mono">SC-014</span> <span className="font-semibold">EXT. ROOFTOP - NIGHT</span></p>
        <p className="text-sm text-muted">Example scene, high fall</p>
      </div>
      <div className="grid sm:grid-cols-2">
        <div className="space-y-3 border-b border-line p-4 sm:border-b-0 sm:border-r sm:p-5">
          <label className="block">
            <span className="flex justify-between"><span>Forecast wind</span><span className="font-mono">{wind} km/h</span></span>
            <input type="range" min={0} max={60} value={wind} onChange={(e) => setWind(Number(e.target.value))} className="mt-2 w-full accent-(--fg)" />
          </label>
          <label className="block">
            <span className="flex justify-between"><span>Crew sign-offs</span><span className="font-mono">{signoffs}</span></span>
            <input type="range" min={0} max={4} value={signoffs} onChange={(e) => setSignoffs(Number(e.target.value))} className="mt-2 w-full accent-(--fg)" />
          </label>
          <Checkbox label="Medic on set" checked={medic} onChange={(e) => setMedic(e.target.checked)} />
          <Checkbox label="Safety harness confirmed" checked={harness} onChange={(e) => setHarness(e.target.checked)} />
        </div>
        <div className="min-h-52 p-4 sm:p-5" aria-live="polite">
          <StatusText status={problems.length ? "blocked" : "approved"} className="text-2xl" />
          {problems.length
            ? <ul className="mt-3 space-y-2">{problems.map((p) => <li key={String(p)}>{p}</li>)}</ul>
            : <p className="mt-3">Every requirement in the rule is met.</p>}
        </div>
      </div>
    </section>
  );
}
