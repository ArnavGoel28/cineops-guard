"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Button, Checkbox, ErrorNote, Field, Input, Loading, PageHeader, Result, Select } from "@/components/ui";
import { api, plain, upload, type Line, type Scene } from "@/lib/api";
import { useChange, useJob, useProduction, useRules } from "@/lib/hooks";

type Proposed = {
  scene_number: string; header: string; description: string; stunt_type: string; location: string; characters: string[];
  dialogue_script: Line[]; risk_rating: string; equipment_required: string[]; safety_precautions: string[]; notes: string;
};
type IntakeResult = { script_id: string; production_id: string; scenes: Proposed[] };

export function Intake() {
  const jobId = useSearchParams().get("job"); // in the address, so a refresh does not lose the review
  return (
    <>
      <PageHeader title="Script intake" note="Upload a screenplay to get a list of proposed scenes. You review them before anything is saved." />
      {jobId ? <Review key={jobId} jobId={jobId} /> : <Upload />}
    </>
  );
}

function Upload() {
  const production = useProduction();
  const router = useRouter();
  const [progress, setProgress] = useState(0);
  const send = useChange(async (file: File) => {
    const script = await api<{ id: string }>(`/scripts?production_id=${production.id}`, "POST");
    return upload<{ job_id: string }>(`/scripts/${script.id}/upload`, file, setProgress);
  }, ({ job_id }) => router.replace(`/intake?job=${job_id}`));
  return (
    <form className="max-w-xl space-y-4" onSubmit={(e) => { e.preventDefault(); send.mutate(new FormData(e.currentTarget).get("file") as File); }}>
      <Field label="Screenplay" hint="PDF with selectable text, or a plain text file. Up to 25 MB.">
        {(id) => <input type="file" name="file" accept=".pdf,.txt,application/pdf,text/plain" required className="control" {...id} />}
      </Field>
      <p className="text-sm text-muted">The text is sent to Google Gemini to find the scenes.</p>
      <ErrorNote error={send.error} />
      {send.isPending && <progress className="w-full accent-(--fg)" value={progress} aria-label="Upload progress" />}
      <Button type="submit" busy={send.isPending}>Upload and read</Button>
    </form>
  );
}

function Review({ jobId }: { jobId: string }) {
  const job = useJob<IntakeResult>(jobId);
  const again = <Link className="link" href="/intake">Upload another script</Link>;
  if (job.error) return <div className="space-y-4"><ErrorNote error={job.error} retry={() => job.refetch()} /><p>{again}</p></div>;
  if (job.data?.status === "failed") return <div className="space-y-4"><ErrorNote error={job.data.error} /><p>{again}</p></div>;
  if (job.data?.status !== "complete" || !job.data.result) {
    return <div className="max-w-xl"><p role="status">Reading the script. A feature-length script can take several minutes. You can leave this page and come back to it.</p><Loading /></div>;
  }
  return <Proposals result={job.data.result} />;
}

function Proposals({ result }: { result: IntakeResult }) {
  const router = useRouter();
  const rules = useRules();
  const [scenes, setScenes] = useState(() => result.scenes.map((s) => ({ ...s, keep: true })));
  const save = useChange(() => api<{ scenes: Scene[] }>("/scenes/batch", "POST", {
    production_id: result.production_id, script_id: result.script_id,
    scenes: scenes.filter((s) => s.keep).map((s) => ({
      scene_number: s.scene_number, header: s.header, description: s.description, stunt_type: s.stunt_type, location: s.location,
      characters: s.characters, dialogue_script: s.dialogue_script, risk_rating: s.risk_rating,
    })),
  }), () => router.push("/schedule"));
  const change = (index: number, patch: Partial<(typeof scenes)[number]>) =>
    setScenes((all) => all.map((s, i) => (i === index ? { ...s, ...patch } : s)));
  const count = scenes.filter((s) => s.keep).length;

  return (
    <Result of={rules}>
      {(all) => (
        <div className="space-y-6">
          <p className="max-w-prose">
            {scenes.length} scenes proposed. Check the stunt type on each one, because it decides which safety rule applies.
            Coordinator, medic, wind, sign-offs and equipment start unconfirmed, so every scene with a stunt will be blocked until someone fills them in.
          </p>
          <ol className="border-t border-line">
            {scenes.map((s, i) => (
              <li key={i} className={`grid gap-x-6 gap-y-3 border-b border-line py-5 lg:grid-cols-[1fr_16rem] ${s.keep ? "" : "opacity-60"}`}>
                <div className="min-w-0 space-y-2">
                  <p><span className="font-mono text-sm text-muted">{s.scene_number}</span> <span className="font-semibold">{s.header}</span></p>
                  <p>{s.description}</p>
                  {s.characters.length > 0 && <p className="text-sm text-muted">Cast: {s.characters.join(", ")}</p>}
                  {(s.equipment_required.length > 0 || s.safety_precautions.length > 0) && (
                    <details className="text-sm">
                      <summary className="link py-1">Suggestions to consider</summary>
                      <p className="mt-1 text-muted">Generated by AI. They are not saved with the scene.</p>
                      <ul className="mt-1 list-disc space-y-1 pl-5">{[...s.equipment_required.map(plain), ...s.safety_precautions].map((x, n) => <li key={n}>{x}</li>)}</ul>
                    </details>
                  )}
                </div>
                <div className="space-y-2">
                  <Input label="Scene number" value={s.scene_number} required maxLength={200} onChange={(e) => change(i, { scene_number: e.target.value })} />
                  <Select label="Stunt type" value={s.stunt_type} onChange={(e) => change(i, { stunt_type: e.target.value })}>
                    <option value="unclassified">unclassified (stays blocked)</option>
                    {all.map((r) => <option key={r.stunt_type} value={r.stunt_type}>{r.stunt_type === "none" ? "none (no stunt)" : plain(r.stunt_type)}</option>)}
                  </Select>
                  <Checkbox label="Save this scene" checked={s.keep} onChange={(e) => change(i, { keep: e.target.checked })} />
                </div>
              </li>
            ))}
          </ol>
          <ErrorNote error={save.error} />
          <div className="flex flex-wrap items-center gap-4">
            <Button busy={save.isPending} disabled={!count || save.isSuccess} onClick={() => save.mutate()}>Save {count} {count === 1 ? "scene" : "scenes"}</Button>
            <Link className="link" href="/intake">Discard and start over</Link>
          </div>
        </div>
      )}
    </Result>
  );
}
