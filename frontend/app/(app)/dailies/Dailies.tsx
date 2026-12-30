"use client";

import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { JobProgress } from "@/components/JobProgress";
import { Button, ErrorNote, Field, Input, PageHeader, Result, Select } from "@/components/ui";
import { api, dateTime, media, seconds, upload, type Clip, type Job, type Scene } from "@/lib/api";
import { useCan, useChange, useProduction, useScenes } from "@/lib/hooks";

export function Dailies() {
  const production = useProduction();
  const can = useCan();
  const scenes = useScenes();
  const clips = useQuery({ queryKey: ["dailies", production.id], queryFn: () => api<Clip[]>(`/dailies?production_id=${production.id}`) });
  const [selected, setSelected] = useState<string>();
  return (
    <>
      <PageHeader title="Dailies" note="AI points at moments to check. No flags does not mean safe." />
      {can("dailies:upload") && clips.data && (scenes.data?.length ?? 0) > 0 && (
        <details open={clips.data.length === 0} className="mb-8 rounded-sm border border-line bg-surface">
          <summary className="px-4 py-3 font-medium">Upload a take</summary>
          <UploadTake scenes={scenes.data!} onUploaded={setSelected} />
        </details>
      )}
      <Result of={clips} empty="No takes uploaded yet.">
        {(all) => {
          const clip = all.find((c) => c.id === selected) ?? all[0];
          const label = (c: Clip) => `${scenes.data?.find((s) => s.id === c.scene_id)?.scene_number ?? "Scene"}, ${dateTime(c.created_at)}`;
          return (
            <div className="space-y-6">
              <Select className="max-w-sm" label="Take" value={clip.id} onChange={(e) => setSelected(e.target.value)}>{all.map((c) => <option key={c.id} value={c.id}>{label(c)}</option>)}</Select>
              <Take key={clip.id} clip={clip} />
            </div>
          );
        }}
      </Result>
    </>
  );
}

function UploadTake({ scenes, onUploaded }: { scenes: Scene[]; onUploaded: (id: string) => void }) {
  const [progress, setProgress] = useState(0);
  const send = useChange(({ scene, file }: { scene: string; file: File }) =>
    upload<{ dailies_id: string; job_id: string }>(`/dailies/upload?scene_id=${scene}`, file, setProgress), (r) => onUploaded(r.dailies_id));
  return (
    <form className="space-y-4 border-t border-line p-4" onSubmit={(e) => {
      e.preventDefault();
      const form = new FormData(e.currentTarget);
      send.mutate({ scene: String(form.get("scene")), file: form.get("file") as File });
    }}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Select label="Scene" name="scene">{scenes.map((s) => <option key={s.id} value={s.id}>{s.scene_number} {s.header}</option>)}</Select>
        <Field label="Video" hint="MP4, MOV or WebM. Google Gemini reviews it.">
          {(id) => <input type="file" name="file" accept="video/mp4,video/quicktime,video/webm" required className="control" {...id} />}
        </Field>
      </div>
      <ErrorNote error={send.error} />
      {send.isPending && <progress className="w-full accent-(--accent)" value={progress} aria-label="Upload progress" />}
      <Button type="submit" busy={send.isPending}>Upload take</Button>
    </form>
  );
}

function Take({ clip }: { clip: Clip }) {
  const can = useCan();
  const video = useRef<HTMLVideoElement>(null);
  const jobs = useQuery({
    queryKey: ["jobs"], queryFn: () => api<Job[]>("/jobs"), enabled: !clip.transcript,
  });
  const job = jobs.data?.find((j) => j.type === "dailies_review" && j.params?.dailies_id === clip.id);
  const reviewed = clip.transcript !== null || clip.safety_hazard_flags !== null;
  const hazards = clip.safety_hazard_flags ?? [];
  const tones = clip.sentiment_flags ?? [];
  const lines = clip.transcript ?? [];
  const vfx = useChange((prompt: string) => api(`/dailies/${clip.id}/generate-vfx`, "POST", { prompt }));
  const score = useChange((genre: string) => api(`/dailies/${clip.id}/generate-score`, "POST", { genre }));

  const jump = (timestamp?: string) => {
    if (!video.current) return;
    video.current.currentTime = seconds(timestamp);
    void video.current.play();
  };
  const Time = ({ at }: { at?: string }) => at
    ? <button type="button" className="link min-h-8 text-sm font-medium tabular-nums" onClick={() => jump(at)} aria-label={`Play from ${at}`}>{at}</button> : null;
  /** A tone note belongs to the last line that started before it. */
  const tonesFor = (index: number) => tones.filter((t) => {
    const at = seconds(t.timestamp);
    return at >= seconds(lines[index].timestamp) && (index === lines.length - 1 || at < seconds(lines[index + 1].timestamp));
  });
  const unplaced = tones.filter((t) => !lines.some((_, i) => tonesFor(i).includes(t)));
  const tone = (t: (typeof tones)[number], i: number) => <p key={i} className="mt-1 text-sm text-unchecked">Tone differs: the script calls for {t.script_tone}, this sounds {t.delivered_tone}.</p>;

  return (
    <div className="grid gap-8 lg:grid-cols-[3fr_2fr]">
      <div className="space-y-6">
        <video ref={video} controls preload="metadata" src={media(clip.video_uri)} className="aspect-video w-full rounded-sm bg-black">
          {clip.captions_uri?.endsWith(".vtt") && <track kind="captions" src={media(clip.captions_uri)} default label="Captions" />}
        </video>
        {!reviewed && (job ? <JobProgress id={job.id} working="Reviewing this take." /> : <p className="text-muted">This take has not been reviewed.</p>)}
        {reviewed && (
          <section>
            <h2 className="mb-2">Possible hazards</h2>
            {clip.safety_hazard_flags === null ? <p className="text-muted">Hazards were not reviewed for this take.</p>
              : hazards.length === 0 ? <p className="text-muted">None flagged. Watch the take before relying on that.</p> : (
                <ul className="border-t border-line">
                  {hazards.map((h, i) => (
                    <li key={i} className="grid grid-cols-[4rem_1fr] gap-3 border-b border-line py-3">
                      <Time at={h.timestamp} />
                      <div><p><span className="font-semibold text-blocked">{h.severity ? `${h.severity[0].toUpperCase()}${h.severity.slice(1)}: ` : ""}</span>{h.hazard}</p>{h.recommended_action && <p className="text-sm text-muted">{h.recommended_action}</p>}</div>
                    </li>
                  ))}
                </ul>
              )}
          </section>
        )}
        {clip.caption_metadata?.summary && <section><h2 className="mb-1">Summary</h2><p className="max-w-prose">{clip.caption_metadata.summary}</p></section>}
        {clip.vfx_concept_uris.length > 0 && (
          <section><h2 className="mb-3">VFX concepts</h2><div className="grid gap-4 sm:grid-cols-2">
            {/* eslint-disable-next-line @next/next/no-img-element -- private files, see SceneMedia */}
            {clip.vfx_concept_uris.map((uri) => <img key={uri} src={media(uri)} alt="Generated VFX concept frame" loading="lazy" className="aspect-video w-full bg-raised object-cover" />)}
          </div></section>
        )}
        {clip.score_audio_uri && <section><h2 className="mb-2">Reference score</h2><audio controls preload="none" src={media(clip.score_audio_uri)} className="w-full" /></section>}
        {can("media:generate") && (
          <details className="border-t border-line pt-4">
            <summary className="link py-1">Generate a VFX concept or score</summary>
            <div className="mt-4 grid gap-6 sm:grid-cols-2">
              <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); vfx.mutate(String(new FormData(e.currentTarget).get("prompt"))); }}>
                <Input label="VFX direction" name="prompt" required minLength={3} maxLength={4000} placeholder="Add rain and practical sparks" />
                <ErrorNote error={vfx.error} /><Button type="submit" look="secondary" busy={vfx.isPending}>Generate frame</Button>
              </form>
              <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); score.mutate(String(new FormData(e.currentTarget).get("genre"))); }}>
                <Input label="Score genre" name="genre" required maxLength={200} defaultValue="action thriller" hint={clip.score_audio_uri ? "Replaces the current score" : undefined} />
                <ErrorNote error={score.error} /><Button type="submit" look="secondary" busy={score.isPending}>Generate score</Button>
              </form>
            </div>
          </details>
        )}
      </div>
      <section className="min-w-0">
        <h2 className="mb-2">Transcript</h2>
        {lines.length === 0 ? <p className="text-muted">{reviewed ? "No dialogue was heard." : "Available once the take is reviewed."}</p> : (
          <ol className="border-t border-line">
            {lines.map((l, i) => (
              <li key={i} className="grid grid-cols-[4rem_1fr] gap-3 border-b border-line py-3">
                <Time at={l.timestamp} />
                <div><p className="text-sm text-muted">{l.speaker}</p><p>{l.text}</p>{tonesFor(i).map(tone)}</div>
              </li>
            ))}
          </ol>
        )}
        {unplaced.map(tone)}
      </section>
    </div>
  );
}
