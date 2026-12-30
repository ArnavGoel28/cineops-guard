"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { needs, Screenplay, Slate, stuntName } from "@/components/film";
import { SceneForm } from "@/components/SceneForm";
import { Button, ConfirmButton, Dialog, ErrorNote, Result, StatusText, TabLinks, Textarea, useTab } from "@/components/ui";
import { api, dateTime, named, shootDay, statusOf, type Check, type Scene } from "@/lib/api";
import { useCan, useChange, useRules } from "@/lib/hooks";
import { Dialogue, Music, Storyboard } from "./SceneMedia";

const TABS: [string, string][] = [["safety", "Safety"], ["storyboard", "Storyboard"], ["audio", "Audio"], ["script", "Script"]];

export function SceneView({ id }: { id: string }) {
  const scene = useQuery({ queryKey: ["scene", id], queryFn: () => api<Scene>(`/scenes/${id}`) });
  return <Result of={scene}>{(s) => <SceneDetail scene={s} />}</Result>;
}

function SceneDetail({ scene }: { scene: Scene }) {
  const can = useCan();
  const router = useRouter();
  const tab = useTab(TABS);
  const [editing, setEditing] = useState(false);
  const archive = useChange(() => api(`/scenes/${scene.id}`, "DELETE"), () => router.replace("/schedule"));
  return (
    <>
      <Slate number={scene.scene_number} title={scene.header || "No slugline"} status={<StatusText status={statusOf(scene)} />} facts={[
        ["Shoot day", shootDay(scene.shoot_date)], ["Stunt", stuntName(scene.stunt_type)],
        ["Location", scene.location || "Not set"], ["Cast", scene.characters.length || "None"],
      ]} />
      <div className="mt-3 flex flex-wrap items-start justify-between gap-x-6">
        <div className="min-w-0 grow"><TabLinks tabs={TABS} label="Scene sections" /></div>
        {can("scene:write") && <div className="mb-5 flex gap-2">
          <Button look="secondary" onClick={() => setEditing(true)}>Edit scene</Button>
          <ConfirmButton label="Archive" title={`Archive ${scene.scene_number}?`} confirm="Archive scene" action={archive}
            body="It leaves the stripboard and cannot be restored from this screen. Its safety history is kept." />
        </div>}
      </div>
      {tab === "safety" && <Safety scene={scene} />}
      {tab === "storyboard" && <Storyboard scene={scene} />}
      {tab === "audio" && <div className="space-y-12"><Music scene={scene} /><Dialogue scene={scene} /></div>}
      {tab === "script" && <div className="mx-auto max-w-3xl"><Screenplay scene={scene} /></div>}
      {editing && <Dialog title={`Edit ${scene.scene_number}`} onClose={() => setEditing(false)}><SceneForm scene={scene} onSaved={() => setEditing(false)} /></Dialog>}
    </>
  );
}

function Safety({ scene }: { scene: Scene }) {
  const can = useCan();
  const rules = useRules();
  const check = useChange(() => api(`/check/${scene.id}`, "POST"));
  const status = statusOf(scene);
  const history = useQuery({ queryKey: ["history", "scene", scene.id], queryFn: () => api<Check[]>(`/compliance-history?scene_id=${scene.id}`) });
  const overridden = history.data?.find((c) => c.id === scene.latest_check_id && c.overridden_by_name);

  return (
    <div className="space-y-8">
      <section>
        <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-3">
          {can("check:run") && <Button busy={check.isPending} onClick={() => check.mutate()}>{status === "unchecked" ? "Run check" : "Check again"}</Button>}
          {status === "blocked" && can("check:override") && <Override scene={scene} disabled={check.isPending} />}
          <p aria-live="polite">
            {status === "unchecked" && (scene.check_outdated ? "The scene or its rule changed after the last check." : "Never checked.")}
            {status === "approved" && (overridden ? `Overridden by ${overridden.overridden_by_name}: ${overridden.override_reason}` : `Every requirement met, ${dateTime(scene.last_checked_at!)}`)}
          </p>
        </div>
        <ErrorNote error={check.error} />
        <Result of={rules}>
          {(all) => {
            const rule = all.find((r) => r.stunt_type === scene.stunt_type);
            if (!rule) return <p className="rounded-sm border border-blocked bg-surface p-4">No safety rule for {named(scene.stunt_type).toLowerCase()}. Edit the scene and pick a stunt type that has one.</p>;
            const wind = scene.forecast_wind_kmh;
            const have = (needed: boolean, confirmed: boolean) => (confirmed ? "Confirmed" : needed ? "Missing" : "Not needed");
            const cells: [string, string, string, boolean][] = [
              ["Stunt coordinator", have(rule.requires_stunt_coordinator, scene.stunt_coordinator_assigned), "", !rule.requires_stunt_coordinator || scene.stunt_coordinator_assigned],
              ["Medic on set", have(rule.requires_medic_onset, scene.medic_onset), "", !rule.requires_medic_onset || scene.medic_onset],
              ["Wind", wind === null ? "Not set" : `${wind} km/h`, `Limit ${rule.max_wind_speed_kmh}`, wind === null ? rule.stunt_type === "none" : wind <= rule.max_wind_speed_kmh],
              ["Crew sign-offs", String(scene.crew_signoffs), `Needs ${rule.min_crew_signoffs}`, scene.crew_signoffs >= rule.min_crew_signoffs],
              ...rule.required_equipment.map((item): [string, string, string, boolean] => {
                const confirmed = scene.equipment_confirmed.includes(item);
                return [named(item), have(true, confirmed), "", confirmed];
              }),
            ];
            return (
              <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-sm border border-line bg-line sm:grid-cols-3">
                {cells.map(([label, value, limit, met]) => (
                  <div key={label} className={`px-4 py-4 last:odd:max-sm:col-span-2 ${met ? "bg-surface" : "bg-[#b3261a] text-white"}`}>
                    <dt className={`flex justify-between gap-2 text-sm ${met ? "text-muted" : ""}`}>{label}<span>{limit}</span></dt>
                    <dd className="slate-type mt-2 text-3xl">{value}</dd>
                  </div>
                ))}
              </dl>
            );
          }}
        </Result>
      </section>

      <section>
        <h2 className="mb-3">History</h2>
        <Result of={history} empty="No checks yet.">
          {(checks) => (
            <ol className="border-t border-line">
              {checks.map((c) => (
                <li key={c.id} className="grid gap-x-5 gap-y-1 border-b border-line py-3 sm:grid-cols-[10rem_1fr]">
                  <time dateTime={c.created_at} className="text-muted">{dateTime(c.created_at)}</time>
                  <div>
                    <StatusText status={c.status} />{" "}
                    <span className="text-muted">{c.overridden_by_name ? `by override, ${c.overridden_by_name}` : c.requested_by_name ? `checked by ${c.requested_by_name}` : ""}</span>
                    {c.override_reason && <p className="mt-1">Reason: {c.override_reason}</p>}
                    {!c.overridden_by_name && c.violations.length > 0 && <p className="mt-1 text-sm text-muted">{needs(c.violations).join(" · ")}</p>}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </Result>
      </section>
    </div>
  );
}

function Override({ scene, disabled }: { scene: Scene; disabled: boolean }) {
  const [open, setOpen] = useState(false);
  const override = useChange((reason: string) => api(`/compliance-checks/${scene.latest_check_id}/override`, "POST", { reason }), () => setOpen(false));
  return (
    <>
      <Button look="danger" disabled={disabled} onClick={() => setOpen(true)}>Override</Button>
      {open && (
        <Dialog title={`Override the block on ${scene.scene_number}`} onClose={() => setOpen(false)}>
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); override.mutate(String(new FormData(e.currentTarget).get("reason"))); }}>
            <p>You are approving this scene on your own authority despite:</p>
            <ul className="space-y-1 border-y border-line py-3">{scene.latest_violations.map((v) => <li key={v}>{v}</li>)}</ul>
            <Textarea label="Why is it safe to go ahead?" name="reason" minLength={10} maxLength={2000} required hint="At least 10 characters. Your name and this reason stay on the record." />
            <ErrorNote error={override.error} />
            <Button type="submit" look="danger" busy={override.isPending}>Override and approve</Button>
          </form>
        </Dialog>
      )}
    </>
  );
}
