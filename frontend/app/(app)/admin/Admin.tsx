"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Checkbox, ConfirmButton, Dialog, ErrorNote, Input, PageHeader, Result, Select, TabLinks, useTab } from "@/components/ui";
import { api, dateTime, named, plain, ROLES, type GrafanaStats, type Production, type Role, type SafetyRule, type User } from "@/lib/api";
import { useCan, useChange, useMe, useProductions, useRules } from "@/lib/hooks";

const TABS: [string, string][] = [["rules", "Safety rules"], ["people", "People"], ["productions", "Productions"], ["activity", "Activity"], ["system", "System"]];

export function Admin() {
  const can = useCan();
  const tab = useTab(TABS);
  if (!can("user:manage")) return <><PageHeader title="Admin" /><p>Only admins can use this page. Ask one if you need something changed.</p></>;
  return (
    <>
      <PageHeader title="Admin" />
      <TabLinks tabs={TABS} label="Admin sections" />
      {{ rules: <Rules />, people: <People />, productions: <Productions />, activity: <Activity />, system: <System /> }[tab]}
    </>
  );
}

function Rules() {
  const rules = useRules();
  const [editing, setEditing] = useState<SafetyRule | "new">();
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4"><p className="max-w-prose text-muted">Changing a rule cancels every approval that relied on it. Those scenes need a new check.</p><Button onClick={() => setEditing("new")}>Add rule</Button></div>
      <Result of={rules}>
        {(all) => (
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Safety rules">
            <table className="min-w-2xl">
              <thead><tr><th scope="col">Stunt type</th><th scope="col">Coordinator</th><th scope="col">Medic</th><th scope="col">Max wind</th><th scope="col">Sign-offs</th><th scope="col">Equipment</th><th scope="col"><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>{all.map((r) => (
                <tr key={r.stunt_type}>
                  <th scope="row" className="text-[0.9375rem] font-semibold text-fg">{named(r.stunt_type)}</th>
                  <td>{r.requires_stunt_coordinator ? "Required" : "No"}</td><td>{r.requires_medic_onset ? "Required" : "No"}</td>
                  <td>{r.max_wind_speed_kmh} km/h</td><td>{r.min_crew_signoffs}</td><td>{r.required_equipment.map(plain).join(", ") || "None"}</td>
                  <td className="text-right"><button type="button" className="link py-1" onClick={() => setEditing(r)} aria-label={`Edit ${plain(r.stunt_type)}`}>Edit</button></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </Result>
      {editing && <RuleDialog rule={editing === "new" ? undefined : editing} onClose={() => setEditing(undefined)} />}
    </div>
  );
}

function RuleDialog({ rule, onClose }: { rule?: SafetyRule; onClose: () => void }) {
  const save = useChange((body: object) => rule ? api(`/safety-rules/${rule.stunt_type}`, "PUT", body) : api("/safety-rules", "POST", body), onClose);
  const remove = useChange(() => api(`/safety-rules/${rule?.stunt_type}`, "DELETE"), onClose);
  return (
    <Dialog title={rule ? `Rule for ${plain(rule.stunt_type)}` : "Add a rule"} onClose={onClose}>
      <form className="space-y-4" onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        const slug = (v: unknown) => String(v).trim().toLowerCase().replace(/[\s-]+/g, "_");
        save.mutate({
          ...(rule ? {} : { stunt_type: slug(f.get("type")) }), requires_stunt_coordinator: f.has("coordinator"), requires_medic_onset: f.has("medic"),
          max_wind_speed_kmh: Number(f.get("wind")), min_crew_signoffs: Number(f.get("signoffs")),
          required_equipment: String(f.get("equipment")).split(",").map(slug).filter(Boolean),
        });
      }}>
        {!rule && <Input label="Stunt type" name="type" required minLength={2} maxLength={50} placeholder="wire work" />}
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="Maximum wind (km/h)" name="wind" type="number" min={0} max={500} step="any" defaultValue={rule?.max_wind_speed_kmh ?? 30} required />
          <Input label="Crew sign-offs needed" name="signoffs" type="number" min={0} max={50} defaultValue={rule?.min_crew_signoffs ?? 2} required />
        </div>
        <Checkbox label="Stunt coordinator required" name="coordinator" defaultChecked={rule?.requires_stunt_coordinator ?? true} />
        <Checkbox label="Medic required on set" name="medic" defaultChecked={rule?.requires_medic_onset ?? true} />
        <Input label="Required equipment" name="equipment" defaultValue={rule?.required_equipment.map(plain).join(", ")} hint="Separate items with commas" />
        <ErrorNote error={save.error} />
        <div className="flex flex-wrap justify-between gap-2">
          <Button type="submit" busy={save.isPending}>Save rule</Button>
          {rule && <ConfirmButton look="danger" label="Delete rule" title={`Delete the ${plain(rule.stunt_type)} rule?`} confirm="Delete rule" action={remove} body="Rules still used by a scene cannot be deleted." />}
        </div>
      </form>
    </Dialog>
  );
}

function People() {
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<User[]>("/users") });
  const [adding, setAdding] = useState(false);
  const [invite, setInvite] = useState<{ user: User; link: string | null }>();
  const link = useMutation({
    mutationFn: async (user: User) => ({ user, ...(await api<{ link: string | null }>(`/users/${user.id}/invite`, "POST")) }), onSuccess: setInvite,
  });
  const add = useChange((body: object) => api<User>("/users", "POST", body), (user) => { setAdding(false); link.mutate(user); });
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4"><p className="max-w-prose text-muted">Each person sets their own password from a one-time link.</p><Button onClick={() => setAdding(true)}>Add person</Button></div>
      <ErrorNote error={link.error} />
      <Result of={users}>{(all) => <ul className="border-t border-line">{all.map((u) => <Person key={u.id} user={u} onInvite={() => link.mutate(u)} inviting={link.isPending} />)}</ul>}</Result>
      {adding && (
        <Dialog title="Add a person" onClose={() => setAdding(false)}>
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); add.mutate(Object.fromEntries(new FormData(e.currentTarget))); }}>
            <Input label="Name" name="display_name" required maxLength={200} />
            <Input label="Email" name="email" type="email" required />
            <Select label="Role" name="role" defaultValue="actor">{Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select>
            <ErrorNote error={add.error} />
            <Button type="submit" busy={add.isPending}>Add and create link</Button>
          </form>
        </Dialog>
      )}
      {invite && <InviteDialog {...invite} onClose={() => setInvite(undefined)} />}
    </div>
  );
}

function InviteDialog({ user, link, onClose }: { user: User; link: string | null; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <Dialog title={link ? `Sign-in link for ${user.display_name}` : "Invitation sent"} onClose={onClose}>
      {link ? (
        <div className="space-y-4">
          <p>Send this to {user.email} yourself, because this site cannot send email. It works once, for seven days. Anyone who has it can take over the account.</p>
          <Input label="Link" value={link} readOnly onFocus={(e) => e.target.select()} />
          <Button onClick={() => navigator.clipboard.writeText(link).then(() => setCopied(true))}>{copied ? "Copied" : "Copy link"}</Button>
        </div>
      ) : <p>A link is on its way to {user.email}. It works for seven days.</p>}
    </Dialog>
  );
}

function Person({ user, onInvite, inviting }: { user: User; onInvite: () => void; inviting: boolean }) {
  const { data: me } = useMe();
  const change = useChange((body: object) => api(`/users/${user.id}`, "PUT", body));
  const deactivate = useChange(() => api(`/users/${user.id}`, "DELETE"));
  return (
    <li className="grid items-center gap-x-6 gap-y-3 border-b border-line py-4 md:grid-cols-[1fr_12rem_auto]">
      <div className="min-w-0"><p className="font-medium">{user.display_name}{user.id === me?.user.id && " (you)"}{user.disabled_at && <span className="text-muted">, deactivated</span>}</p><p className="truncate text-sm text-muted">{user.email}</p></div>
      <select className="control" aria-label={`Role of ${user.display_name}`} value={user.role} disabled={change.isPending || Boolean(user.disabled_at)} onChange={(e) => change.mutate({ role: e.target.value as Role })}>
        {Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      <div className="flex flex-wrap gap-2 md:w-60">
        {user.disabled_at ? <Button look="secondary" busy={change.isPending} onClick={() => change.mutate({ disabled: false })}>Reactivate</Button> : <>
          <Button look="secondary" disabled={inviting} onClick={onInvite}>New link</Button>
          <ConfirmButton label="Deactivate" title={`Deactivate ${user.display_name}?`} confirm="Deactivate" action={deactivate} body="They are signed out at once and cannot sign in. Their name stays on past checks. You can reactivate them later." />
        </>}
      </div>
      {change.error && <div className="md:col-span-3"><ErrorNote error={change.error} /></div>}
    </li>
  );
}

function Productions() {
  const productions = useProductions();
  return <Result of={productions} empty="No productions yet. Create one from the menu.">{(all) => <ul className="border-t border-line">{all.map((p) => <ProductionRow key={p.id} production={p} />)}</ul>}</Result>;
}

function ProductionRow({ production }: { production: Production }) {
  const rename = useChange((name: string) => api(`/productions/${production.id}`, "PUT", { name }));
  const archive = useChange(() => api(`/productions/${production.id}`, "DELETE"));
  return (
    <li className="border-b border-line py-4">
      <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); rename.mutate(String(new FormData(e.currentTarget).get("name"))); }}>
        <Input className="min-w-56 grow" label={`Title, created ${dateTime(production.created_at)}`} name="name" defaultValue={production.name} required maxLength={200} />
        <Button type="submit" look="secondary" busy={rename.isPending}>Rename</Button>
        <ConfirmButton label="Archive" title={`Archive ${production.name}?`} confirm="Archive production" action={archive} body="It disappears for everyone, with all its scenes, and cannot be restored from this screen. Safety history stays in the database." />
      </form>
      <div className="mt-2"><ErrorNote error={rename.error} /></div>
    </li>
  );
}

type AuditEvent = { id: string; action: string; target_id: string | null; detail: Record<string, unknown> | null; user_name: string | null; created_at: string };

function Activity() {
  const events = useQuery({ queryKey: ["audit"], queryFn: () => api<AuditEvent[]>("/audit-events?limit=200") });
  return (
    <Result of={events} empty="Nothing recorded yet.">
      {(all) => (
        <ul className="border-t border-line">{all.map((e) => (
          <li key={e.id} className="border-b border-line">
            <details>
              <summary className="grid gap-x-5 py-2.5 sm:grid-cols-[9rem_1fr_1fr]"><time className="text-muted" dateTime={e.created_at}>{dateTime(e.created_at)}</time><span>{e.user_name ?? "Unknown person"}</span><span>{named(e.action)}</span></summary>
              <pre className="overflow-x-auto pb-4 font-script text-xs text-muted">{JSON.stringify({ target: e.target_id, ...e.detail }, null, 2)}</pre>
            </details>
          </li>
        ))}</ul>
      )}
    </Result>
  );
}

function System() {
  const grafana = useQuery({ queryKey: ["grafana"], queryFn: () => api<GrafanaStats>("/grafana/stats") });
  const test = useMutation({ mutationFn: () => api<{ status: string; message: string; model: string }>("/api/test-gemini") });
  return (
    <div className="max-w-prose space-y-10">
      <section className="space-y-3">
        <h2>Google Gemini</h2>
        <p className="text-muted">Sends one very small request to see whether the configured key works.</p>
        <Button look="secondary" busy={test.isPending} onClick={() => test.mutate()}>Test the connection</Button>
        <ErrorNote error={test.error ?? (test.data?.status === "error" ? test.data.message : null)} />
        {test.data?.status === "success" && <p role="status">{test.data.message} Model: <span className="font-script text-sm">{test.data.model}</span></p>}
      </section>
      <section className="space-y-3">
        <h2>Grafana</h2>
        <Result of={grafana}>{(g) => !g.is_configured ? <p className="text-muted">Not connected. Set GRAFANA_URL and GRAFANA_API_KEY on the server to send each check as an annotation.</p>
          : <p>{g.total_pushed} sent and {g.failed_pushes} failed since the server started.{g.last_pushed_at ? ` Last sent ${dateTime(g.last_pushed_at)}.` : ""} <a className="link" href={g.grafana_url!} target="_blank" rel="noreferrer">Open Grafana</a></p>}</Result>
      </section>
    </div>
  );
}
