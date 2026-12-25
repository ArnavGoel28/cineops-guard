"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { PAPER, paperOf, sceneNo } from "@/components/film";
import { PageHeader, Result } from "@/components/ui";
import { api, type CastMember } from "@/lib/api";
import { useProduction, useScenes } from "@/lib/hooks";

export function Cast() {
  const production = useProduction();
  const cast = useQuery({ queryKey: ["cast", production.id], queryFn: () => api<CastMember[]>(`/actor-profiles?production_id=${production.id}`) });
  const scenes = useScenes();
  return (
    <>
      <PageHeader title="Cast" note="Pick a scene to rehearse it." />
      <Result of={cast} empty="No characters yet. They come in with a script.">
        {(members) => (
          <ul className="overflow-hidden rounded-sm border border-line bg-surface">
            {members.map((m) => {
              const current = (scenes.data ?? []).filter((s) => m.assigned_scene_ids.includes(s.id));
              const lines = current.reduce((n, s) => n + (m.dialogues_by_scene[s.id]?.length ?? 0), 0);
              return (
                <li key={m.id} className="grid items-center gap-x-6 gap-y-3 border-b border-line px-4 py-4 last:border-b-0 sm:grid-cols-[16rem_1fr_5rem]">
                  <div><h2 className="slate-type text-2xl">{m.character_name}</h2><p className="text-sm text-muted">{m.actor_name}</p></div>
                  <ul className="flex flex-wrap gap-1.5">
                    {current.map((s) => (
                      <li key={s.id}><Link href={`/rehearsal?scene=${s.id}&character=${encodeURIComponent(m.character_name)}`} aria-label={`Rehearse ${s.scene_number} as ${m.character_name}`}
                        className={`slate-type grid h-10 min-w-10 place-items-center rounded-sm border border-ink/40 px-2 text-xl text-ink hover:brightness-95 ${PAPER[paperOf(s.header)][1]}`}>{sceneNo(s.scene_number)}</Link></li>
                    ))}
                  </ul>
                  <p className="text-sm text-muted sm:text-right">{lines} {lines === 1 ? "line" : "lines"}</p>
                </li>
              );
            })}
          </ul>
        )}
      </Result>
    </>
  );
}
