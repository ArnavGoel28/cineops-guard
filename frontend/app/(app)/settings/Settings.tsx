"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button, ErrorNote, Input, PageHeader, Result, Select } from "@/components/ui";
import { api, dateTime, ROLES, type Me } from "@/lib/api";
import { useChange, useMe } from "@/lib/hooks";

export function Settings() {
  const me = useMe();
  return (
    <>
      <PageHeader title="Settings" />
      <Result of={me}>{(data) => <div className="max-w-md space-y-10"><Profile me={data} /><Theme /><Password me={data} /><Sessions /></div>}</Result>
    </>
  );
}

function Profile({ me }: { me: Me }) {
  const save = useChange((display_name: string) => api("/auth/me", "PATCH", { display_name }));
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); save.mutate(String(new FormData(e.currentTarget).get("name"))); }}>
      <h2>Profile</h2>
      <p className="text-muted">{me.user.email}<br />{ROLES[me.user.role]}. An admin can change your email or role.</p>
      <Input label="Name" name="name" defaultValue={me.user.display_name} required maxLength={200} autoComplete="name" />
      <ErrorNote error={save.error} />
      <div className="flex items-center gap-3"><Button type="submit" busy={save.isPending}>Save name</Button>{save.isSuccess && <span role="status">Saved</span>}</div>
    </form>
  );
}

function Theme() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme ?? "light");
  return (
    <section className="space-y-4">
      <h2>Appearance</h2>
      <Select label="Theme" value={theme} onChange={(e) => {
        const next = e.target.value;
        setTheme(next);
        localStorage.setItem("theme", next);
        document.documentElement.dataset.theme = next;
      }}><option value="dark">Dark</option><option value="light">Light, for bright sets</option></Select>
    </section>
  );
}

function Password({ me }: { me: Me }) {
  const [done, setDone] = useState(false);
  const save = useChange((body: object) => api("/auth/password", "POST", body), () => setDone(true));
  return (
    <form className="space-y-4" onSubmit={(e) => {
      e.preventDefault();
      setDone(false);
      const form = e.currentTarget;
      save.mutate(Object.fromEntries(new FormData(form)), { onSuccess: () => form.reset() });
    }}>
      <h2>{me.has_password ? "Change password" : "Add a password"}</h2>
      {me.has_password && <Input label="Current password" name="current_password" type="password" autoComplete="current-password" required />}
      <Input label="New password" name="new_password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required hint="12 characters or more. This signs you out on other devices." />
      <ErrorNote error={save.error} />
      <div className="flex items-center gap-3"><Button type="submit" busy={save.isPending}>Save password</Button>{done && <span role="status">Password saved</span>}</div>
    </form>
  );
}

function Sessions() {
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: () => api<{ created_at: string; last_seen_at: string; current: boolean }[]>("/auth/sessions") });
  const end = useChange(() => api("/auth/sessions", "DELETE"));
  return (
    <section className="space-y-4">
      <h2>Where you are signed in</h2>
      <Result of={sessions}>
        {(all) => <>
          <ul className="border-t border-line">{all.map((s) => (
            <li key={s.created_at} className="flex justify-between gap-4 border-b border-line py-2.5"><span>{s.current ? "This device" : "Another device"}</span><span className="text-muted">Active {dateTime(s.last_seen_at)}</span></li>
          ))}</ul>
          {all.length > 1 && <Button look="secondary" busy={end.isPending} onClick={() => end.mutate()}>Sign out other devices</Button>}
        </>}
      </Result>
      <ErrorNote error={end.error} />
    </section>
  );
}
