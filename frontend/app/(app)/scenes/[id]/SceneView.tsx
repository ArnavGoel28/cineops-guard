"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { SceneForm } from "@/components/SceneForm";
import { Button, ConfirmButton, Dialog, ErrorNote, PageHeader, Result, StatusText, TabLinks, Textarea, useTab } from "@/components/ui";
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
      <PageHeader title={<><span className="font-mono text-[0.8em] font-medium">{scene.scene_number}</span> {scene.header}</>}
        note={[shootDay(scene.shoot_date), scene.location].filter(Boolean).join(" · ")}>
        {can("scene:write") && <>
          <Button look="secondary" onClick={() => setEditing(true)}>Edit scene</Button>
          <ConfirmButton label="Archive" title={`Archive ${scene.scene_number}?`} confirm="Archive scene" action={archive}
            body="It leaves the schedule and cannot be restored from this screen. Its safety history is kept." />
        </>}
      </PageHeader>
      <TabLinks tabs={TABS} label="Scene sections" />
      {tab === "safety" && <Safety scene={scene} />}
      {tab === "storyboard" && <Storyboard scene={scene} />}
      {tab === "audio" && <div className="space-y-12"><Music scene={scene} /><Dialogue scene={scene} /></div>}
      {tab === "script" && <Script scene={scene} />}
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
    <div className="space-y-10">
      <section aria-live="polite">
        <StatusText status={status} className="text-3xl" />
        {status === "unchecked" && <p className="mt-2 text-muted">{scene.check_outdated ? "The scene or its rule changed after the last check, so that result no longer counts." : "No safety check has been run."}</p>}
        {status === "blocked" && <ul className="mt-3 space-y-1.5">{scene.latest_violations.map((v) => <li key={v}>{v}</li>)}</ul>}
        {status === "approved" && <p className="mt-2 text-muted">{overridden ? `Overridden by ${overridden.overridden_by_name}: ${overridden.override_reason}` : `Every requirement was met on ${dateTime(scene.last_checked_at!)}.`}</p>}
        <div className="mt-5 flex flex-wrap gap-2">
          {can("check:run") && <Button busy={check.isPending} onClick={() => check.mutate()}>{status === "unchecked" ? "Run check" : "Check again"}</Button>}
          {status === "blocked" && can("check:override") && <Override scene={scene} />}
        </div>
        <div className="mt-3"><ErrorNote error={check.error} /></div>
      </section>

      <section>
        <h2 className="mb-2">{named(scene.stunt_type)}: what the rule asks for</h2>
        <Result of={rules}>
          {(all) => {
            const rule = all.find((r) => r.stunt_type === scene.stunt_type);
            if (!rule) return <p className="text-muted">There is no rule for this stunt type, so the scene cannot be approved. Edit the scene and choose a type that has one.</p>;
            const yes = (v: boolean) => (v ? "Confirmed" : "Not confirmed");
            const wind = scene.forecast_wind_kmh;
            const rows: [string, string, string, boolean][] = [
              ["Stunt coordinator", rule.requires_stunt_coordinator ? "Required" : "Not required", yes(scene.stunt_coordinator_assigned), !rule.requires_stunt_coordinator || scene.stunt_coordinator_assigned],
              ["Medic on set", rule.requires_medic_onset ? "Required" : "Not required", yes(scene.medic_onset), !rule.requires_medic_onset || scene.medic_onset],
              ["Wind", `Up to ${rule.max_wind_speed_kmh} km/h`, wind === null ? "Not set" : `${wind} km/h`, wind === null ? rule.stunt_type === "none" : wind <= rule.max_wind_speed_kmh],
              ["Crew sign-offs", `At least ${rule.min_crew_signoffs}`, String(scene.crew_signoffs), scene.crew_signoffs >= rule.min_crew_signoffs],
              ...rule.required_equipment.map((item): [string, string, string, boolean] => {
                const have = scene.equipment_confirmed.includes(item);
                return [named(item), "Required", yes(have), have];
              }),
            ];
            return (
              <table className="max-w-2xl">
                <thead><tr><th scope="col">Item</th><th scope="col">Rule</th><th scope="col">Recorded</th></tr></thead>
                <tbody>{rows.map(([item, need, have, met]) => (
                  <tr key={item}><th scope="row" className="text-[0.9375rem] text-fg">{item}</th><td className="text-muted">{need}</td><td className={met ? "" : "font-medium text-blocked"}>{have}</td></tr>
                ))}</tbody>
              </table>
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
                    {!c.overridden_by_name && c.violations.length > 0 && <p className="mt-1 text-sm text-muted">{c.violations.join(" ")}</p>}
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

function Override({ scene }: { scene: Scene }) {
  const [open, setOpen] = useState(false);
  const override = useChange((reason: string) => api(`/compliance-checks/${scene.latest_check_id}/override`, "POST", { reason }), () => setOpen(false));
  return (
    <>
      <Button look="danger" onClick={() => setOpen(true)}>Override</Button>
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

function Script({ scene }: { scene: Scene }) {
  return (
    <div className="max-w-prose space-y-6">
      <p>{scene.description || <span className="text-muted">No description.</span>}</p>
      {scene.dialogue_script.length > 0 ? (
        <div className="space-y-4 font-mono text-sm">
          {scene.dialogue_script.map((line, i) => line.speaker?.toUpperCase() === "ACTION" ? <p key={i}>{line.text}</p> : (
            <div key={i} className="pl-[12%]">
              <p className="pl-[18%]">{line.speaker}</p>
              {line.pause_hint && <p className="pl-[9%] text-muted">({line.pause_hint})</p>}
              <p className="max-w-[36ch]">{line.text}</p>
            </div>
          ))}
        </div>
      ) : <p className="text-muted">No dialogue recorded. Script intake fills this in.</p>}
    </div>
  );
}
