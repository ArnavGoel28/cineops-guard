"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Button, ConfirmButton, ErrorNote, PageHeader, Result } from "@/components/ui";
import { api, send, type Production } from "@/lib/api";
import { useChange, useProduction, useProductions } from "@/lib/hooks";

type Message = { id: string; role: "user" | "assistant"; content: string; created_at: string };
type Action = { id: string; kind: string; summary: string; status: "pending" | "running" | "done" | "declined" | "failed"; result: Record<string, unknown> | null; created_at: string };
type Thread = { id: string; title: string; production_id: string | null; created_at: string };
type ThreadDetail = Thread & { messages: Message[]; actions: Action[] };
type StreamEvent =
  | { type: "thread"; id: string } | { type: "text"; delta: string } | { type: "lookup"; name: string }
  | { type: "action"; action: Action } | { type: "done" } | { type: "error"; message: string };

const QUESTIONS = ["Which scenes are blocked, and why?", "What does a high fall need before it can be approved?", "What is scheduled next?"];
const LOOKUPS: Record<string, string> = { find_scenes: "Looking through the board", get_scene: "Reading the scene", get_check_history: "Reading past checks", get_safety_rules: "Reading the safety rules" };

async function* events(message: string, production: string, thread?: string): AsyncGenerator<StreamEvent> {
  const response = await send("/chat", "POST", { message, production_id: production, session_id: thread ?? null });
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += value;
    const parts = buffer.split("\n\n");
    buffer = parts.pop()!;
    for (const part of parts) yield JSON.parse(part.slice(6));
  }
}

export function Assistant() {
  const [threadId, setThreadId] = useState<string>();
  const threads = useQuery({ queryKey: ["threads"], queryFn: () => api<Thread[]>("/chat/threads") });
  return (
    <>
      <PageHeader title="Assistant" note="Nothing changes until you confirm it." />
      <div className="grid gap-8 lg:grid-cols-[1fr_14rem]">
        <Conversation threadId={threadId} setThreadId={setThreadId} />
        <aside className="space-y-3 border-t border-line pt-5 lg:border-t-0 lg:pt-0">
          <Button look="secondary" className="w-full" onClick={() => setThreadId(undefined)}>New conversation</Button>
          <h2 className="pt-2 text-sm text-muted">Earlier</h2>
          <Result of={threads}>
            {(all) => all.length === 0 ? <p className="text-sm text-muted">None yet.</p> : (
              <ul>{all.map((t) => (
                <li key={t.id}><button type="button" onClick={() => setThreadId(t.id)} aria-current={t.id === threadId || undefined}
                  className="w-full truncate rounded-sm px-2 py-2 text-left text-sm text-muted hover:text-fg aria-[current]:bg-raised aria-[current]:text-fg">{t.title}</button></li>
              ))}</ul>
            )}
          </Result>
        </aside>
      </div>
    </>
  );
}

function Conversation({ threadId, setThreadId }: { threadId?: string; setThreadId: (id?: string) => void }) {
  const production = useProduction();
  const productions = useProductions();
  const client = useQueryClient();
  const thread = useQuery({ queryKey: ["thread", threadId], queryFn: () => api<ThreadDetail>(`/chat/threads/${threadId}`), enabled: Boolean(threadId) });
  const [live, setLive] = useState<{ question: string; answer: string; note: string } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [draft, setDraft] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const detail = threadId ? thread.data : undefined;
  const remove = useChange(() => api(`/chat/threads/${threadId}`, "DELETE"), () => setThreadId(undefined));
  const about = productions.data?.find((p: Production) => p.id === (detail?.production_id ?? production.id));

  useEffect(() => { if (live || detail) end.current?.scrollIntoView({ block: "nearest" }); }, [live, detail]);

  async function ask(question: string) {
    setError(null); setDraft(""); setLive({ question, answer: "", note: "Thinking" });
    let id = threadId;
    try {
      for await (const event of events(question, production.id, threadId)) {
        if (event.type === "thread") id = event.id;
        if (event.type === "text") setLive((l) => l && { ...l, answer: l.answer + event.delta });
        if (event.type === "lookup") setLive((l) => l && { ...l, note: LOOKUPS[event.name] ?? "Preparing a suggestion" });
        if (event.type === "error") throw new Error(event.message);
      }
    } catch (e) {
      setError(e);
      setDraft(question); // so nothing has to be typed again
    }
    if (id) await client.invalidateQueries({ queryKey: ["thread", id] });
    if (id !== threadId) setThreadId(id);
    await client.invalidateQueries({ queryKey: ["threads"] });
    setLive(null);
  }

  const items = [...(detail?.messages ?? []).map((m) => ({ at: m.created_at, key: m.id, node: <Bubble role={m.role} text={m.content} /> })),
    ...(detail?.actions ?? []).map((a) => ({ at: a.created_at, key: a.id, node: <ActionCard action={a} /> }))]
    .sort((a, b) => a.at.localeCompare(b.at));

  return (
    <div className="min-w-0">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3 text-sm text-muted">
        <span>About {about?.name ?? production.name}</span>
        {threadId && <ConfirmButton label="Delete conversation" title="Delete this conversation?" body="Its messages cannot be recovered. Actions you confirmed stay done." confirm="Delete" action={remove} />}
      </div>
      <div className="min-h-72 space-y-5">
        {threadId && !detail && <Result of={thread}>{() => null}</Result>}
        {!threadId && !live && (
          <ul className="grid gap-px overflow-hidden rounded-sm border border-line bg-line">{QUESTIONS.map((q) => <li key={q}><button type="button" className="w-full bg-surface px-4 py-4 text-left text-lg hover:bg-raised" onClick={() => ask(q)}>{q}</button></li>)}</ul>
        )}
        {items.map((i) => <div key={i.key}>{i.node}</div>)}
        {live && <>
          <Bubble role="user" text={live.question} />
          {live.answer ? <Bubble role="assistant" text={live.answer} /> : <p role="status" className="text-muted">{live.note}…</p>}
        </>}
        <ErrorNote error={error} />
        <div ref={end} />
      </div>
      <form className="sticky bottom-0 mt-6 flex items-end gap-2 bg-bg py-4" onSubmit={(e) => { e.preventDefault(); if (draft.trim()) void ask(draft.trim()); }}>
        <label htmlFor="message" className="sr-only">Message</label>
        <textarea id="message" className="control resize-none" rows={2} maxLength={4000} value={draft} placeholder="Ask about this production" onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }} />
        <Button type="submit" busy={Boolean(live)}>Send</Button>
      </form>
      <p className="text-xs text-muted">Google Gemini writes the answers and can be wrong. Trust the status on the scene.</p>
    </div>
  );
}

function Bubble({ role, text }: { role: "user" | "assistant"; text: string }) {
  return role === "user"
    ? <p className="ml-auto w-fit max-w-[85%] whitespace-pre-wrap break-words rounded-sm bg-accent px-3.5 py-2 text-on-accent"><span className="sr-only">You: </span>{text}</p>
    : <p className="max-w-prose whitespace-pre-wrap break-words rounded-sm border border-line bg-surface px-4 py-3"><span className="sr-only">Assistant: </span>{text}</p>;
}

function describe({ status, result }: Action): string {
  if (status === "declined") return "You declined this.";
  if (status === "running") return "Running.";
  if (status === "failed") return `This did not work. ${result?.error ?? ""}`;
  if (result?.total !== undefined) return `Done: ${result.approved} approved, ${result.blocked} blocked${result.error ? `, ${result.error} could not be checked` : ""}.`;
  if (result?.shoot_date) return `Done: ${result.scene_number} moved to ${result.shoot_date}.`;
  return `Done: ${result?.scene_number} is ${result?.status}. ${((result?.violations as string[]) ?? []).join(" ")}`;
}

function ActionCard({ action }: { action: Action }) {
  const answer = useChange((reply: "confirm" | "decline") => api(`/chat/actions/${action.id}/${reply}`, "POST"));
  return (
    <div className="max-w-prose rounded-sm border-2 border-accent bg-surface p-4">
      <p className="font-medium">{action.summary}</p>
      {action.status === "pending" ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button busy={answer.isPending} onClick={() => answer.mutate("confirm")}>Confirm</Button>
          <Button look="secondary" disabled={answer.isPending} onClick={() => answer.mutate("decline")}>No thanks</Button>
        </div>
      ) : <p className="mt-1 text-muted">{describe(action)}</p>}
      <div className="mt-2"><ErrorNote error={answer.error} /></div>
    </div>
  );
}
