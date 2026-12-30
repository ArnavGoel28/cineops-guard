"use client";

import { useQuery } from "@tanstack/react-query";
import { JobProgress } from "@/components/JobProgress";
import { Button, ErrorNote, Input, Result, Select, Textarea } from "@/components/ui";
import { api, dateTime, media, query, type Asset, type Scene } from "@/lib/api";
import { useCan, useChange } from "@/lib/hooks";

function useAssets(scene: Scene, type: Asset["type"]) {
  return useQuery({
    queryKey: ["assets", scene.id, type],
    queryFn: () => api<Asset[]>(`/media-assets${query({ scene_id: scene.id, type })}`),
  });
}

function Approval({ asset }: { asset: Asset }) {
  const can = useCan();
  const approve = useChange(() => api(`/media-assets/${asset.id}/approve`, "POST"));
  if (asset.approved) return <span>Approved for use</span>;
  return (
    <span className="inline-flex flex-wrap items-center gap-3">
      <span className="text-muted">Draft</span>
      {can("media:approve") && <Button look="secondary" busy={approve.isPending} onClick={() => approve.mutate()}>Approve for use</Button>}
      <ErrorNote error={approve.error} />
    </span>
  );
}

export function Storyboard({ scene }: { scene: Scene }) {
  const can = useCan();
  const assets = useAssets(scene, "storyboard_panel");
  const start = useChange((body: object) => api<{ job_id: string }>("/generate/storyboard", "POST", { scene_id: scene.id, ...body }));
  return (
    <div className="space-y-8">
      <Result of={assets} empty="No storyboard panels yet.">
        {(panels) => (
          <ol className="grid gap-x-6 gap-y-8 sm:grid-cols-2">
            {panels.map((p, i) => (
              <li key={p.id}>
                {/* Private files behind the session cookie, so the image optimizer cannot fetch them. */}
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={media(p.storage_uri)} alt={`Storyboard panel: ${p.prompt_used ?? scene.description}`} loading="lazy" className="aspect-video w-full rounded-sm bg-raised object-cover" />
                <div className="mt-2 flex min-h-10 flex-wrap items-center justify-between gap-2 text-sm"><span className="slate-type text-lg">Panel {i + 1}</span><Approval asset={p} /></div>
              </li>
            ))}
          </ol>
        )}
      </Result>
      {can("media:generate") && (
        <form className="max-w-xl space-y-4 border-t border-line pt-6" onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          start.mutate({ description: form.get("description"), style_notes: form.get("style") || null, n_panels: Number(form.get("panels")) });
        }}>
          <h2>Generate panels</h2>
          <Textarea label="What to draw" name="description" required minLength={3} maxLength={4000} defaultValue={scene.description} />
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Style notes" name="style" maxLength={500} placeholder="High contrast, 35mm" />
            <Select label="Panels" name="panels" defaultValue="4">{[1, 2, 3, 4, 5, 6].map((n) => <option key={n}>{n}</option>)}</Select>
          </div>
          <ErrorNote error={start.error} />
          <JobProgress id={start.data?.job_id} working="Drawing the panels. This can take a few minutes." />
          <Button type="submit" busy={start.isPending}>Generate</Button>
        </form>
      )}
    </div>
  );
}

function AudioList({ assets }: { assets: Asset[] }) {
  return (
    <ul className="border-t border-line">
      {assets.map((a) => (
        <li key={a.id} className="space-y-2 border-b border-line py-4">
          <p className="line-clamp-2 text-sm">{a.prompt_used ?? "No description"}</p>
          <audio controls preload="none" src={media(a.storage_uri)} className="w-full max-w-xl" />
          <p className="flex flex-wrap items-center justify-between gap-2 text-sm"><span className="text-muted">{dateTime(a.created_at)}</span><Approval asset={a} /></p>
        </li>
      ))}
    </ul>
  );
}

export function Music({ scene }: { scene: Scene }) {
  const can = useCan();
  const assets = useAssets(scene, "mood_music");
  const start = useChange((body: object) => api<{ job_id: string }>("/generate/music", "POST", { scene_id: scene.id, ...body }));
  return (
    <section className="space-y-5">
      <h2>Reference music</h2>
      <Result of={assets} empty="No reference music yet.">{(list) => <AudioList assets={list} />}</Result>
      {can("media:generate") && (
        <form className="max-w-xl space-y-4" onSubmit={(e) => { e.preventDefault(); start.mutate(Object.fromEntries(new FormData(e.currentTarget))); }}>
          <Textarea label="Mood" name="description" required minLength={3} maxLength={4000} defaultValue={scene.description} />
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Genre" name="genre" required maxLength={200} defaultValue="cinematic" />
            <Select label="Intensity" name="intensity" defaultValue="medium"><option>low</option><option>medium</option><option>high</option></Select>
          </div>
          <ErrorNote error={start.error} />
          <JobProgress id={start.data?.job_id} working="Composing about 30 seconds of music." />
          <Button type="submit" busy={start.isPending}>Generate music</Button>
        </form>
      )}
    </section>
  );
}

export function Dialogue({ scene }: { scene: Scene }) {
  const can = useCan();
  const assets = useAssets(scene, "dialogue_read");
  const spoken = scene.dialogue_script.filter((l) => l.text && l.speaker && l.speaker.toUpperCase() !== "ACTION");
  const speakers = [...new Set(spoken.map((l) => l.speaker!))];
  const read = useChange((voices: string[]) => api("/generate/dialogue-read", "POST", {
    scene_id: scene.id,
    dialogue_lines: spoken.filter((l) => voices.includes(l.speaker!)).slice(0, 40).map((l) => ({ character: l.speaker, line: l.text!.slice(0, 1000) })),
  }));
  return (
    <section className="space-y-5">
      <h2>Dialogue read</h2>
      <Result of={assets} empty="No dialogue reads yet.">{(list) => <AudioList assets={list} />}</Result>
      {can("media:generate") && (speakers.length === 0 ? <p className="text-muted">This scene has no dialogue recorded.</p> : (
        <form className="max-w-xl space-y-4" onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          read.mutate([String(form.get("first")), String(form.get("second") || "")]);
        }}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Select label="First voice" name="first" defaultValue={speakers[0]}>{speakers.map((s) => <option key={s}>{s}</option>)}</Select>
            <Select label="Second voice" name="second" defaultValue={speakers[1] ?? ""}><option value="">None</option>{speakers.map((s) => <option key={s}>{s}</option>)}</Select>
          </div>
          <p className="text-sm text-muted">Reads up to 40 lines between these two characters.</p>
          <ErrorNote error={read.error} />
          <Button type="submit" busy={read.isPending}>Read the lines</Button>
        </form>
      ))}
    </section>
  );
}
