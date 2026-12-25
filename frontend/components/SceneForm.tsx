"use client";

import { useState } from "react";
import { api, named, plain, type Scene, type SceneFacts } from "@/lib/api";
import { useChange, useProduction, useRules } from "@/lib/hooks";
import { Button, Checkbox, ErrorNote, Input, Result, Select, Textarea } from "./ui";

/** Adds a scene, or edits one. Safety facts start unconfirmed: someone has to vouch for each. */
export function SceneForm({ scene, onSaved }: { scene?: Scene; onSaved: (scene: Scene) => void }) {
  const production = useProduction();
  const rules = useRules();
  const [type, setType] = useState(scene?.stunt_type ?? "unclassified");
  const save = useChange((body: Partial<SceneFacts> & { scene_number: string }) => scene
    ? api<Scene>(`/scenes/${scene.id}`, "PUT", body)
    : api<Scene>("/scenes", "POST", { ...body, production_id: production.id }), onSaved);

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    const extra = text("other_equipment").split(",").map((s) => s.trim().toLowerCase().replaceAll(" ", "_")).filter(Boolean);
    save.mutate({
      scene_number: text("scene_number"), header: text("header"), description: text("description"), location: text("location"),
      stunt_type: type, shoot_date: text("shoot_date") || null,
      forecast_wind_kmh: text("wind") === "" ? null : Number(text("wind")),
      stunt_coordinator_assigned: form.has("coordinator"), medic_onset: form.has("medic"),
      crew_signoffs: Number(text("signoffs") || 0),
      equipment_confirmed: [...new Set([...form.getAll("equipment").map(String), ...extra])],
    });
  }

  return (
    <Result of={rules}>
      {(all) => {
        const rule = all.find((r) => r.stunt_type === type);
        const equipment = [...new Set([...(rule?.required_equipment ?? []), ...(scene?.equipment_confirmed ?? [])])];
        return (
          <form onSubmit={submit} className="space-y-5">
            <div className="grid gap-4 sm:grid-cols-[8rem_1fr]">
              <Input label="Scene" name="scene_number" defaultValue={scene?.scene_number} required maxLength={200} placeholder="SC-014" />
              <Input label="Slugline" name="header" defaultValue={scene?.header} maxLength={300} placeholder="EXT. ROOFTOP - NIGHT" />
            </div>
            <Textarea label="What happens" name="description" defaultValue={scene?.description} />
            <div className="grid gap-4 sm:grid-cols-2">
              <Input label="Location" name="location" defaultValue={scene?.location} maxLength={300} />
              <Input label="Shoot date" name="shoot_date" type="date" defaultValue={scene?.shoot_date ?? ""} />
            </div>
            <fieldset className="space-y-4 border-t border-line pt-4">
              <legend className="sr-only">Safety facts</legend>
              <h3>Safety facts</h3>
              <Select label="Stunt type" value={type} onChange={(e) => setType(e.target.value)}
                hint={type === "none" ? "Use this only when nobody is at physical risk." : !rule ? "This type has no safety rule, so the scene stays blocked." : undefined}>
                {!all.some((r) => r.stunt_type === type) && <option value={type}>{plain(type)} (no rule)</option>}
                {all.map((r) => <option key={r.stunt_type} value={r.stunt_type}>{r.stunt_type === "none" ? "none (no stunt)" : plain(r.stunt_type)}</option>)}
              </Select>
              <div className="grid gap-4 sm:grid-cols-2">
                <Input label="Forecast wind (km/h)" name="wind" type="number" min={0} max={500} step="any" defaultValue={scene?.forecast_wind_kmh ?? ""}
                  hint={rule ? `Limit ${rule.max_wind_speed_kmh}. Enter 0 for an interior.` : "Enter 0 for an interior."} />
                <Input label="Crew sign-offs" name="signoffs" type="number" min={0} max={500} defaultValue={scene?.crew_signoffs ?? 0}
                  hint={rule ? `Needs ${rule.min_crew_signoffs}` : undefined} />
              </div>
              <div className="grid gap-x-4 sm:grid-cols-2">
                <Checkbox label="Stunt coordinator assigned" name="coordinator" defaultChecked={scene?.stunt_coordinator_assigned} hint={rule?.requires_stunt_coordinator ? "Required" : undefined} />
                <Checkbox label="Medic on set" name="medic" defaultChecked={scene?.medic_onset} hint={rule?.requires_medic_onset ? "Required" : undefined} />
                {equipment.map((item) => (
                  <Checkbox key={item} name="equipment" value={item} label={`${named(item)} confirmed`} defaultChecked={scene?.equipment_confirmed.includes(item)}
                    hint={rule?.required_equipment.includes(item) ? "Required" : undefined} />
                ))}
              </div>
              <Input label="Other confirmed equipment" name="other_equipment" hint="Separate items with commas" />
            </fieldset>
            <ErrorNote error={save.error} />
            <Button type="submit" busy={save.isPending}>{scene ? "Save changes" : "Add scene"}</Button>
          </form>
        );
      }}
    </Result>
  );
}
