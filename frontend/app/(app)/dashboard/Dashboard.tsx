"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { CheckAllButton, CheckAllResult, useCheckAll } from "@/components/CheckAll";
import { PageHeader, Result, StatusText } from "@/components/ui";
import { api, dateTime, shootDay, statusOf, today, type Check, type GrafanaStats, type Scene } from "@/lib/api";
import { useProduction, useScenes } from "@/lib/hooks";

function headline(scenes: Scene[]): string {
  const open = scenes.filter((s) => statusOf(s) !== "approved").length;
  if (!open) return scenes.length === 1 ? "The scene is cleared" : `All ${scenes.length} scenes are cleared`;
  return `${open} of ${scenes.length} ${scenes.length === 1 ? "scene is" : "scenes are"} not cleared`;
}

function SceneRows({ scenes }: { scenes: Scene[] }) {
  return (
    <ul className="border-t border-line">
      {scenes.map((s) => (
        <li key={s.id} className="grid gap-x-5 gap-y-1 border-b border-line py-3 sm:grid-cols-[6.5rem_1fr_7rem]">
          <Link href={`/scenes/${s.id}`} className="link font-mono">{s.scene_number}</Link>
          <div className="min-w-0">
            <p className="font-medium">{s.header || s.location || "No slugline"}</p>
            {s.latest_violations.length > 0 && <p className="text-sm text-muted">{s.latest_violations.join(" ")}</p>}
            {s.check_outdated && <p className="text-sm text-muted">Something changed since the last check.</p>}
          </div>
          <StatusText status={statusOf(s)} />
        </li>
      ))}
    </ul>
  );
}

export function Dashboard() {
  const production = useProduction();
  const scenes = useScenes();
  const check = useCheckAll();
  const history = useQuery({
    queryKey: ["history", production.id], queryFn: () => api<Check[]>(`/compliance-history?production_id=${production.id}&limit=8`),
  });
  const grafana = useQuery({ queryKey: ["grafana"], queryFn: () => api<GrafanaStats>("/grafana/stats") });

  return (
    <>
      <PageHeader title={production.name}><CheckAllButton check={check} /></PageHeader>
      <CheckAllResult check={check} />
      <Result of={scenes} empty={<>No scenes yet. Add them on the <Link className="link" href="/schedule">schedule</Link>, or start from a <Link className="link" href="/intake">script</Link>.</>}>
        {(all) => {
          const nextDay = all.map((s) => s.shoot_date).filter((d): d is string => !!d && d >= today()).sort()[0];
          const next = all.filter((s) => s.shoot_date === nextDay && nextDay);
          const later = all.filter((s) => statusOf(s) !== "approved" && !next.includes(s) && (!s.shoot_date || s.shoot_date >= today()));
          return (
            <div className="space-y-10">
              <section>
                <h2 className="text-muted">{nextDay ? `Next shoot day: ${shootDay(nextDay)}` : "No upcoming shoot day"}</h2>
                {next.length > 0 ? <><p className="mb-4 mt-1 text-2xl font-semibold">{headline(next)}</p><SceneRows scenes={next} /></>
                  : <p className="mt-1 text-muted">Give scenes a shoot date to see what is coming up.</p>}
              </section>
              {later.length > 0 && (
                <section>
                  <h2 className="mb-3">{next ? "Also not cleared" : "Not cleared"}</h2>
                  <SceneRows scenes={later.slice(0, 8)} />
                  {later.length > 8 && <p className="mt-3"><Link className="link" href="/schedule">See all {later.length} on the schedule</Link></p>}
                </section>
              )}
            </div>
          );
        }}
      </Result>
      <section className="mt-10">
        <h2 className="mb-3">Recent checks</h2>
        <Result of={history} empty="No checks have been run in this production.">
          {(checks) => (
            <ul className="border-t border-line text-sm">
              {checks.map((c) => (
                <li key={c.id} className="flex flex-wrap gap-x-4 gap-y-1 border-b border-line py-2.5">
                  <Link className="link w-26 font-mono" href={`/scenes/${c.scene_id}`}>{c.scene_number}</Link>
                  <StatusText status={c.status} className="w-20" />
                  <span className="grow text-muted">{c.overridden_by_name ? `Overridden by ${c.overridden_by_name}` : c.requested_by_name ?? "Automatic"}</span>
                  <time dateTime={c.created_at} className="text-muted">{dateTime(c.created_at)}</time>
                </li>
              ))}
            </ul>
          )}
        </Result>
        {grafana.data && (
          <p className="mt-4 text-sm text-muted">
            {!grafana.data.is_configured ? "Grafana is not connected. Checks are recorded here only."
              : `Grafana: ${grafana.data.total_pushed} sent and ${grafana.data.failed_pushes} failed since the server started.`}
          </p>
        )}
      </section>
    </>
  );
}
