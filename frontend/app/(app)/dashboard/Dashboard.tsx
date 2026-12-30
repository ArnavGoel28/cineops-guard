"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { CheckAllButton, CheckAllResult, useCheckAll } from "@/components/CheckAll";
import { Facts, needs, sceneNo, Strips } from "@/components/film";
import { Result, StatusText } from "@/components/ui";
import { api, dateTime, shootDay, statusOf, today, type Check, type Scene } from "@/lib/api";
import { useProduction, useScenes } from "@/lib/hooks";

export function Dashboard() {
  const production = useProduction();
  const scenes = useScenes();
  const check = useCheckAll();
  const history = useQuery({
    queryKey: ["history", production.id], queryFn: () => api<Check[]>(`/compliance-history?production_id=${production.id}&limit=6`),
  });

  return (
    <>
      <CheckAllResult check={check} />
      <Result of={scenes} empty={<><h1 className="mb-3 text-fg">{production.name}</h1>Start from a <Link className="link" href="/intake">script</Link>, or add scenes to the <Link className="link" href="/schedule">stripboard</Link>.</>}>
        {(all) => {
          const days = [...new Set(all.map((s) => s.shoot_date).filter((d): d is string => Boolean(d)))].sort();
          const day = days.find((d) => d >= today());
          const next = all.filter((s) => day && s.shoot_date === day);
          const later = all.filter((s) => statusOf(s) !== "approved" && !next.includes(s) && (!s.shoot_date || s.shoot_date >= today()));
          const wind = Math.max(...next.map((s) => s.forecast_wind_kmh ?? -1));
          return (
            <div className="space-y-8">
              <section className="overflow-hidden rounded-sm border border-line bg-surface">
                <div className="flex flex-wrap items-end justify-between gap-5 px-4 py-5 sm:px-6">
                  <div>
                    <p className="font-medium text-muted">{production.name}</p>
                    <h1 className="mt-1 text-5xl sm:text-7xl">{day ? shootDay(day).replace(/,? \d{4}$/, "") : "No shoot day set"}</h1>
                  </div>
                  <CheckAllButton check={check} />
                </div>
                {day && <Facts className="border-t border-line" items={[
                  ["Shoot day", `${days.indexOf(day) + 1} of ${days.length}`],
                  ["Scenes", next.length],
                  ["Cleared", `${next.filter((s) => statusOf(s) === "approved").length} of ${next.length}`],
                  ["Cast", new Set(next.flatMap((s) => s.characters)).size],
                  ["Top wind", wind < 0 ? "Not set" : `${wind} km/h`],
                ]} />}
              </section>
              {day ? (
                <div className="grid items-start gap-8 lg:grid-cols-[1fr_18rem]">
                  <Strips scenes={next} />
                  <StillNeeded scenes={next} />
                </div>
              ) : <p className="text-muted">Give a scene a date on the <Link className="link" href="/schedule">stripboard</Link>.</p>}
              {later.length > 0 && (
                <section>
                  <h2 className="mb-3">{day ? "Coming up, not cleared" : "Not cleared"}</h2>
                  <Strips scenes={later.slice(0, 6)} />
                  {later.length > 6 && <p className="mt-3"><Link className="link" href="/schedule">All {later.length}</Link></p>}
                </section>
              )}
            </div>
          );
        }}
      </Result>
      {history.data && history.data.length > 0 && (
        <section className="mt-8">
          <h2 className="mb-3">Latest checks</h2>
          <ul className="grid gap-px overflow-hidden rounded-sm border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
            {history.data.map((c) => (
              <li key={c.id} className="flex items-center gap-3 bg-surface px-4 py-3">
                <Link className="slate-type w-10 text-2xl hover:text-accent" href={`/scenes/${c.scene_id}`} aria-label={c.scene_number}>{sceneNo(c.scene_number)}</Link>
                <div className="min-w-0 grow text-sm"><p className="truncate">{c.overridden_by_name ? `Override: ${c.overridden_by_name}` : c.requested_by_name ?? "Automatic"}</p><time dateTime={c.created_at} className="text-muted">{dateTime(c.created_at)}</time></div>
                <StatusText status={c.status} />
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

/** What someone has to bring, book or sign before the day can go ahead. */
function StillNeeded({ scenes }: { scenes: Scene[] }) {
  const missing = new Map<string, string[]>();
  for (const s of scenes) for (const need of needs(s.latest_violations)) missing.set(need, [...(missing.get(need) ?? []), sceneNo(s.scene_number)]);
  const unchecked = scenes.filter((s) => statusOf(s) === "unchecked").length;
  return (
    <section className="rounded-sm border border-line bg-surface p-4">
      <h2>Still needed</h2>
      {missing.size > 0 ? (
        <ul className="mt-2">{[...missing].map(([need, where]) => (
          <li key={need} className="flex justify-between gap-3 border-t border-line py-2"><span className="font-medium">{need}</span><span className="text-muted">Sc {where.join(", ")}</span></li>
        ))}</ul>
      ) : <p className="mt-1 text-muted">{unchecked ? "Run the checks to find out." : "Nothing. Every scene is cleared."}</p>}
      {missing.size > 0 && unchecked > 0 && <p className="mt-2 text-sm text-muted">{unchecked} not checked yet</p>}
    </section>
  );
}
