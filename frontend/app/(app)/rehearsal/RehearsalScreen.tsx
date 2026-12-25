"use client";

import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Button, Checkbox, ErrorNote, Input, PageHeader, Result, Select } from "@/components/ui";
import { api, dateTime, type Rehearsal, type Scene } from "@/lib/api";
import { useCan, useChange, useProduction, useScenes } from "@/lib/hooks";
import { LiveRehearsal } from "@/lib/liveRehearsal";

export function RehearsalScreen() {
  const production = useProduction();
  const scenes = useScenes();
  return (
    <>
      <PageHeader title="Rehearsal" note="Run your lines with an AI scene partner that listens and answers aloud." />
      <Result of={scenes} empty="Scenes from this production will appear here once they are added.">
        {(all) => {
          const playable = all.filter((s) => s.characters.length > 0);
          return playable.length ? <Room scenes={playable} /> : <p className="text-muted">None of the scenes in {production.name} have characters yet. Script intake adds them.</p>;
        }}
      </Result>
      {scenes.data && <Past scenes={scenes.data} />}
    </>
  );
}

function Room({ scenes }: { scenes: Scene[] }) {
  const params = useSearchParams();
  const [sceneId, setSceneId] = useState(params.get("scene") ?? "");
  const scene = scenes.find((s) => s.id === sceneId) ?? scenes[0];
  const [chosen, setCharacter] = useState(params.get("character") ?? "");
  const character = scene.characters.find((c) => c.toUpperCase() === chosen.toUpperCase()) ?? scene.characters[0];
  const [useMic, setUseMic] = useState(true);
  const [state, setState] = useState<"idle" | "connecting" | "live" | "ending">("idle");
  const [lines, setLines] = useState<{ speaker: string; text: string }[]>([]);
  const [notes, setNotes] = useState<string | null>();
  const [error, setError] = useState<unknown>(null);
  const live = useRef<LiveRehearsal>(null);
  const create = useChange((id: string) => api<Rehearsal>("/rehearsal-sessions", "POST", { scene_id: id }));

  useEffect(() => () => live.current?.stop(), []);

  async function start() {
    setState("connecting"); setLines([]); setNotes(undefined); setError(null);
    const session = new LiveRehearsal((event) => {
      if (event.type === "ready") setState("live");
      if (event.type === "transcript") {
        setLines((all) => {
          const last = all.at(-1);
          return last?.speaker === event.speaker ? [...all.slice(0, -1), { ...last, text: last.text + event.text }] : [...all, event];
        });
      }
      if (event.type === "session_end") { setState("idle"); setNotes(event.summary); }
      if (event.type === "error") { setState("idle"); setError(event.message); }
    });
    live.current = session;
    try {
      const { id } = await create.mutateAsync(scene.id);
      await session.start(id, character, useMic);
    } catch (e) {
      session.stop();
      setState("idle");
      setError(e instanceof DOMException ? "The microphone is not available. Allow it in your browser, or turn it off here and type your lines." : e);
    }
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[18rem_1fr] lg:gap-12">
      <div className="space-y-4">
        <Select label="Scene" value={scene.id} disabled={state !== "idle"} onChange={(e) => setSceneId(e.target.value)}>
          {scenes.map((s) => <option key={s.id} value={s.id}>{s.scene_number} {s.header}</option>)}
        </Select>
        <Select label="You play" value={character} disabled={state !== "idle"} onChange={(e) => setCharacter(e.target.value)}>
          {scene.characters.map((c) => <option key={c}>{c}</option>)}
        </Select>
        <Checkbox label="Use my microphone" hint="Headphones stop the partner hearing itself" checked={useMic} disabled={state !== "idle"} onChange={(e) => setUseMic(e.target.checked)} />
        {state === "idle" ? <Button className="w-full" onClick={start}>Start rehearsal</Button>
          : <Button className="w-full" look="secondary" busy={state !== "live"} onClick={() => { setState("ending"); live.current?.end(); }}>End and get notes</Button>}
        <p role="status" className="text-sm text-muted">
          {{ idle: "Up to 14 minutes per session. The transcript is saved; the audio is not.", connecting: "Connecting…", live: useMic ? "Listening. Say your first line." : "Connected. Type your first line.", ending: "Writing notes…" }[state]}
        </p>
        <ErrorNote error={error} />
      </div>
      <div className="min-w-0 space-y-6">
        {lines.length > 0 ? (
          <ol className="space-y-3" aria-label="Live transcript">{lines.map((l, i) => <li key={i}><span className="block text-sm text-muted">{l.speaker}</span>{l.text}</li>)}</ol>
        ) : (
          <div className="space-y-3">
            <h2>{scene.header}</h2>
            {scene.dialogue_script.length ? scene.dialogue_script.map((l, i) => (
              <p key={i} className={l.speaker?.toUpperCase() === character.toUpperCase() ? "font-medium" : "text-muted"}><span className="mr-2 font-mono text-sm">{l.speaker}</span>{l.text}</p>
            )) : <p className="text-muted">No dialogue is recorded for this scene, so the partner will improvise from the description.</p>}
          </div>
        )}
        {state === "live" && (
          <form className="flex items-end gap-2" onSubmit={(e) => {
            e.preventDefault();
            const text = String(new FormData(e.currentTarget).get("line")).trim();
            if (text) live.current?.say(text);
            e.currentTarget.reset();
          }}>
            <Input className="grow" label="Type a line" name="line" maxLength={2000} autoComplete="off" />
            <Button type="submit" look="secondary">Say it</Button>
          </form>
        )}
        {notes !== undefined && <section className="border-t border-line pt-4"><h2 className="mb-2">Notes</h2><p className="whitespace-pre-wrap">{notes ?? "No notes could be written for this session. The transcript is saved below."}</p></section>}
      </div>
    </div>
  );
}

function Past({ scenes }: { scenes: Scene[] }) {
  const can = useCan();
  const sessions = useQuery({ queryKey: ["rehearsals"], queryFn: () => api<Rehearsal[]>("/rehearsal-sessions") });
  return (
    <section className="mt-12">
      <h2 className="mb-3">{can("rehearsal:view_all") ? "Everyone's sessions" : "Your sessions"}</h2>
      <Result of={sessions}>
        {(all) => {
          const done = all.filter((s) => (s.transcript || s.summary) && scenes.some((x) => x.id === s.scene_id));
          return done.length ? (
            <ul className="border-t border-line">
              {done.map((s) => (
                <li key={s.id} className="border-b border-line">
                  <details>
                    <summary className="flex gap-5 py-3"><span className="font-mono">{scenes.find((x) => x.id === s.scene_id)?.scene_number}</span><span className="text-muted">{dateTime(s.started_at)}</span></summary>
                    <div className="max-w-prose space-y-4 pb-5">
                      {s.summary && <p className="whitespace-pre-wrap">{s.summary}</p>}
                      {s.transcript && <p className="whitespace-pre-wrap border-t border-line pt-4 text-sm text-muted">{s.transcript}</p>}
                    </div>
                  </details>
                </li>
              ))}
            </ul>
          ) : <p className="text-muted">No finished sessions yet.</p>;
        }}
      </Result>
    </section>
  );
}
