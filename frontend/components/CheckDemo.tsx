"use client";

import { useState } from "react";
import { needs, Slate } from "./film";
import { Checkbox, StatusText } from "./ui";

/** The landing page example. It mirrors the default high_fall rule; real checks only ever run on the server. */
export function CheckDemo() {
  const [wind, setWind] = useState(31);
  const [signoffs, setSignoffs] = useState(2);
  const [medic, setMedic] = useState(true);
  const [harness, setHarness] = useState(false);
  const problems = needs([
    !medic && "No on-set medic confirmed.",
    wind > 25 && `Forecast wind ${wind} km/h exceeds the 25 km/h limit for high fall.`,
    signoffs < 2 && `Only ${signoffs} of 2 required crew sign-offs.`,
    !harness && "Missing required equipment: safety harness.",
  ].filter((p): p is string => Boolean(p)));

  return (
    <section aria-label="Example safety check">
      <Slate as="p" number="14" title="Ext. rooftop - night" status={<StatusText status={problems.length ? "blocked" : "approved"} />}
        facts={[["Stunt", "High fall"], ["Still needed", problems.join(", ") || "Nothing"]]} />
      <div className="mt-3 grid gap-x-8 gap-y-3 rounded-sm border border-line bg-surface p-4 sm:grid-cols-2 sm:p-5">
        <label className="block">
          <span className="flex justify-between"><span>Forecast wind</span><span className="font-medium">{wind} km/h</span></span>
          <input type="range" min={0} max={60} value={wind} onChange={(e) => setWind(Number(e.target.value))} className="mt-2 w-full accent-(--accent)" />
        </label>
        <label className="block">
          <span className="flex justify-between"><span>Crew sign-offs</span><span className="font-medium">{signoffs}</span></span>
          <input type="range" min={0} max={4} value={signoffs} onChange={(e) => setSignoffs(Number(e.target.value))} className="mt-2 w-full accent-(--accent)" />
        </label>
        <Checkbox label="Medic on set" checked={medic} onChange={(e) => setMedic(e.target.checked)} />
        <Checkbox label="Safety harness" checked={harness} onChange={(e) => setHarness(e.target.checked)} />
      </div>
    </section>
  );
}
