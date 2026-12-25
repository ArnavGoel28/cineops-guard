"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { api, ApiError, ROLES, type Me, type Production } from "@/lib/api";
import { ProductionContext, useCan, useChange, useMe, useProductions } from "@/lib/hooks";
import { Button, Dialog, ErrorNote, Input, Loading } from "./ui";

const NAV: [string, string, string?][] = [
  ["/dashboard", "Overview"], ["/schedule", "Schedule"], ["/intake", "Script intake", "script:import"], ["/actors", "Cast"],
  ["/rehearsal", "Rehearsal"], ["/dailies", "Dailies"], ["/assistant", "Assistant"], ["/estimate", "Box-office estimate"],
  ["/admin", "Admin", "user:manage"],
];

function NewProduction({ onClose, onCreated }: { onClose: () => void; onCreated: (production: Production) => void }) {
  const create = useChange((name: string) => api<Production>("/productions", "POST", { name }), onCreated);
  return (
    <Dialog title="New production" onClose={onClose}>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); create.mutate(String(new FormData(e.currentTarget).get("name"))); }}>
        <Input label="Title" name="name" required maxLength={200} autoFocus />
        <ErrorNote error={create.error} />
        <Button type="submit" busy={create.isPending}>Create production</Button>
      </form>
    </Dialog>
  );
}

function Menu({ me, productions, current, select, onNew }: {
  me: Me; productions: Production[]; current?: Production; select: (id: string) => void; onNew: () => void;
}) {
  const path = usePathname();
  const can = useCan();
  const router = useRouter();
  const client = useQueryClient();
  const [error, setError] = useState<unknown>(null);
  const id = useId(); // this menu is on the page twice

  async function signOut() {
    try {
      await api("/auth/logout", "POST");
      client.clear();
      router.replace("/login");
    } catch (e) {
      setError(e);
    }
  }

  return (
    <div className="flex min-h-full flex-col gap-6 px-4 py-5">
      <Link href="/dashboard" className="hidden text-lg font-semibold tracking-tight [font-stretch:115%] lg:block">CineOps Guard</Link>
      <div className="space-y-2">
        <label className="block text-sm text-muted" htmlFor={id}>Production</label>
        <select id={id} className="control" value={current?.id ?? ""} onChange={(e) => select(e.target.value)} disabled={!productions.length}>
          {!productions.length && <option value="">None yet</option>}
          {productions.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        {can("production:create") && <button type="button" className="link py-1 text-sm" onClick={onNew}>New production</button>}
      </div>
      <nav aria-label="Main">
        <ul>
          {NAV.filter(([, , permission]) => !permission || can(permission)).map(([href, name]) => {
            const here = path.startsWith(href) || (href === "/schedule" && path.startsWith("/scenes"));
            return (
              <li key={href}>
                <Link href={href} aria-current={here ? "page" : undefined}
                  className="-mx-2 block rounded-sm px-2 py-2 text-muted hover:text-fg aria-[current]:bg-raised aria-[current]:font-medium aria-[current]:text-fg">
                  {name}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="mt-auto space-y-1 border-t border-line pt-4 text-sm">
        <p className="font-medium">{me.user.display_name}</p>
        <p className="text-muted">{ROLES[me.user.role]}</p>
        <p className="flex gap-4 pt-1">
          <Link className="link py-1" href="/settings">Settings</Link>
          <button type="button" className="link py-1" onClick={signOut}>Sign out</button>
        </p>
        <ErrorNote error={error} />
      </div>
    </div>
  );
}

const NEEDS_NO_PRODUCTION = ["/admin", "/settings", "/estimate"];

export function Shell({ children }: { children: React.ReactNode }) {
  const me = useMe();
  const signedOut = me.error instanceof ApiError && me.error.status === 401;
  const router = useRouter();
  useEffect(() => {
    if (signedOut) router.replace(`/login?next=${encodeURIComponent(location.pathname + location.search)}`);
  }, [signedOut, router]);

  if (signedOut) return null;
  if (me.error && !me.data) return <main className="mx-auto max-w-lg px-5 py-24"><ErrorNote error={me.error} retry={() => me.refetch()} /></main>;
  if (!me.data) return <main className="mx-auto max-w-5xl px-5 py-10"><Loading /></main>;
  return <Frame me={me.data}>{children}</Frame>;
}

function Frame({ me, children }: { me: Me; children: React.ReactNode }) {
  const path = usePathname();
  const productions = useProductions();
  const can = useCan();
  const [chosen, setChosen] = useState(() => localStorage.getItem("production"));
  const [creating, setCreating] = useState(false);
  const drawer = useRef<HTMLDialogElement>(null);
  const list = productions.data ?? [];
  const current = list.find((p) => p.id === chosen) ?? list[0];

  useEffect(() => drawer.current?.close(), [path]);

  function select(id: string) {
    localStorage.setItem("production", id);
    setChosen(id);
  }

  const menu = <Menu me={me} productions={list} current={current} select={select} onNew={() => { drawer.current?.close(); setCreating(true); }} />;
  let content = children;
  if (current) {
    content = <ProductionContext key={current.id} value={{ production: current, select }}>{children}</ProductionContext>;
  } else if (!NEEDS_NO_PRODUCTION.some((p) => path.startsWith(p))) {
    content = productions.data ? (
      <div className="max-w-prose space-y-3">
        <h1>No productions yet</h1>
        <p className="text-muted">
          {can("production:create") ? "Create one to add scenes and check them against your safety rules."
            : "An admin, director or assistant director needs to create one first."}
        </p>
        {can("production:create") && <Button onClick={() => setCreating(true)}>New production</Button>}
      </div>
    ) : productions.error ? <ErrorNote error={productions.error} retry={() => productions.refetch()} /> : <Loading />;
  }

  return (
    <div className="lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]">
      <a href="#content" className="sr-only z-10 bg-fg px-4 py-2 text-bg focus:not-sr-only focus:fixed">Skip to content</a>
      <aside className="sticky top-0 hidden h-dvh overflow-y-auto border-r border-line bg-surface lg:block">{menu}</aside>
      <header className="sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-line bg-surface px-4 py-1.5 lg:hidden">
        <span className="truncate font-semibold">{current?.name ?? "CineOps Guard"}</span>
        <Button look="secondary" onClick={() => drawer.current?.showModal()}>Menu</Button>
      </header>
      <dialog ref={drawer} aria-label="Menu" onClick={(e) => e.target === e.currentTarget && drawer.current?.close()}
        className="ml-auto h-dvh max-h-none w-[min(20rem,85vw)] border-l border-line bg-surface text-fg lg:hidden">
        <div className="flex justify-end px-4 pt-3"><button type="button" className="link py-2 text-sm" onClick={() => drawer.current?.close()}>Close menu</button></div>
        {menu}
      </dialog>
      <main id="content" tabIndex={-1} className="mx-auto w-full max-w-6xl px-4 py-7 outline-none sm:px-8 sm:py-9">{content}</main>
      {creating && <NewProduction onClose={() => setCreating(false)} onCreated={(p) => { select(p.id); setCreating(false); }} />}
    </div>
  );
}
