"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { PageHeader, Result } from "@/components/ui";
import { api, type CastMember } from "@/lib/api";
import { useProduction, useScenes } from "@/lib/hooks";

export function Cast() {
  const production = useProduction();
  const cast = useQuery({ queryKey: ["cast", production.id], queryFn: () => api<CastMember[]>(`/actor-profiles?production_id=${production.id}`) });
  const scenes = useScenes();
  return (
    <>
      <PageHeader title="Cast" note={production.name} />
      <Result of={cast} empty="No characters yet. They are added when you save scenes from a script.">
        {(members) => (
          <table>
            <thead><tr><th scope="col">Character</th><th scope="col" className="hidden sm:table-cell">Actor</th><th scope="col">Scenes</th><th scope="col">Lines</th></tr></thead>
            <tbody>
              {members.map((m) => {
                const current = (scenes.data ?? []).filter((s) => m.assigned_scene_ids.includes(s.id));
                return (
                  <tr key={m.id}>
                    <th scope="row" className="text-[0.9375rem] font-semibold text-fg">{m.character_name}</th>
                    <td className="hidden text-muted sm:table-cell">{m.actor_name}</td>
                    <td>
                      <ul className="flex flex-wrap gap-x-4 gap-y-1">
                        {current.map((s) => <li key={s.id}><Link className="link font-mono text-sm" href={`/rehearsal?scene=${s.id}&character=${encodeURIComponent(m.character_name)}`} aria-label={`Rehearse ${s.scene_number} as ${m.character_name}`}>{s.scene_number}</Link></li>)}
                      </ul>
                    </td>
                    <td className="font-mono">{current.reduce((n, s) => n + (m.dialogues_by_scene[s.id]?.length ?? 0), 0)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Result>
      <p className="mt-4 text-sm text-muted">Choose a scene number to rehearse it as that character.</p>
    </>
  );
}
