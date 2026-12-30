"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, ApiError, ROLES, type Me, type Production } from "@/lib/api";
import { ProductionContext, useCan, useChange, useMe, useProductions } from "@/lib/hooks";
import { Mark } from "./film";
import { Button, Dialog, ErrorNote, Input, Loading } from "./ui";

const NAV: [string, string, string?][] = [
  ["/dashboard", "Call sheet"], ["/schedule", "Stripboard"], ["/intake", "Script", "script:import"], ["/actors", "Cast"],
  ["/rehearsal", "Rehearsal"], ["/dailies", "Dailies"], ["/assistant", "Assistant"],
];
const MORE: [string, string, string?][] = [["/estimate", "Box office"], ["/admin", "Admin", "user:manage"], ["/settings", "Settings"]];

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

function Links({ items, className }: { items: typeof NAV; className: string }) {
  const path = usePathname();
  const can = useCan();
  return items.filter(([, , permission]) => !permission || can(permission)).map(([href, name]) => (
    <li key={href}>
      <Link href={href} aria-current={path.startsWith(href) || (href === "/schedule" && path.startsWith("/scenes")) ? "page" : undefined} className={className}>{name}</Link>
    </li>
  ));
}

function SignOut({ className }: { className: string }) {
  const router = useRouter();
  const client = useQueryClient();
  const [error, setError] = useState<unknown>(null);
  async function signOut() {
    try {
      await api("/auth/logout", "POST");
      client.clear();
      router.replace("/login");
    } catch (e) {
      setError(e);
    }
  }
  return <><button type="button" className={className} onClick={signOut}>Sign out</button><ErrorNote error={error} /></>;
}

function ProductionPicker({ productions, current, select, onNew }: {
  productions: Production[]; current?: Production; select: (id: string) => void; onNew: () => void;
}) {
  const can = useCan();
  return (
    <select aria-label="Production" className="control font-medium" value={current?.id ?? ""} onChange={(e) => (e.target.value === "new" ? onNew() : select(e.target.value))}>
      {!productions.length && <option value="">No production</option>}
      {productions.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      {can("production:create") && <option value="new">New production…</option>}
    </select>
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
  const account = useRef<HTMLDetailsElement>(null);
  const list = productions.data ?? [];
  const current = list.find((p) => p.id === chosen) ?? list[0];

  useEffect(() => {
    drawer.current?.close();
    account.current?.removeAttribute("open");
  }, [path]);

  function select(id: string) {
    localStorage.setItem("production", id);
    setChosen(id);
  }

  const picker = <ProductionPicker productions={list} current={current} select={select} onNew={() => { drawer.current?.close(); setCreating(true); }} />;
  const row = "block w-full rounded-sm px-3 py-2 text-left hover:bg-raised aria-[current]:font-medium aria-[current]:text-accent";
  let content = children;
  if (current) {
    content = <ProductionContext key={current.id} value={{ production: current, select }}>{children}</ProductionContext>;
  } else if (!NEEDS_NO_PRODUCTION.some((p) => path.startsWith(p))) {
    content = productions.data ? (
      <div className="max-w-prose space-y-3">
        <h1>No productions yet</h1>
        <p className="text-muted">
          {can("production:create") ? "Create one to start boarding scenes."
            : "Ask an admin, director or assistant director to create one."}
        </p>
        {can("production:create") && <Button onClick={() => setCreating(true)}>New production</Button>}
      </div>
    ) : productions.error ? <ErrorNote error={productions.error} retry={() => productions.refetch()} /> : <Loading />;
  }

  return (
    <>
      <a href="#content" className="sr-only z-30 bg-fg px-4 py-2 text-bg focus:not-sr-only focus:fixed">Skip to content</a>
      <header className="sticky top-0 z-20 border-b border-line bg-surface">
        <div className="mx-auto flex h-15 max-w-7xl items-center gap-4 px-4 sm:px-6">
          <Link href="/dashboard" className="flex items-center gap-2.5" aria-label="CineOps Guard"><Mark /><span className="slate-type hidden text-xl xl:block">CineOps Guard</span></Link>
          <div className="min-w-0 grow lg:w-44 lg:grow-0 xl:w-64">{picker}</div>
          <nav aria-label="Main" className="hidden grow lg:block">
            <ul className="flex"><Links items={NAV} className="flex h-15 items-center border-b-2 border-transparent px-2.5 text-muted hover:text-fg aria-[current]:border-accent aria-[current]:font-medium aria-[current]:text-accent xl:px-3.5" /></ul>
          </nav>
          <details ref={account} className="relative hidden lg:block" onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && e.currentTarget.removeAttribute("open")}>
            <summary className="list-none rounded-sm border border-control px-3 py-1.5 text-sm font-medium hover:bg-raised">Account</summary>
            <div className="absolute right-0 mt-2 w-56 rounded-sm border border-line bg-surface p-1.5 shadow-md">
              <p className="border-b border-line px-3 pb-2 pt-1 text-sm"><span className="block font-medium">{me.user.display_name}</span><span className="text-muted">{ROLES[me.user.role]}</span></p>
              <ul className="pt-1.5"><Links items={MORE} className={row} /><li><SignOut className={row} /></li></ul>
            </div>
          </details>
          <Button look="secondary" className="lg:hidden" onClick={() => drawer.current?.showModal()}>Menu</Button>
        </div>
      </header>
      <dialog ref={drawer} aria-label="Menu" onClick={(e) => e.target === e.currentTarget && drawer.current?.close()}
        className="ml-auto h-dvh max-h-none w-[min(20rem,85vw)] border-l border-line bg-surface p-3 text-fg lg:hidden">
        <div className="flex items-center justify-between pb-2 pl-3"><p className="text-sm text-muted">{me.user.display_name}</p><button type="button" className="link p-2 text-sm" onClick={() => drawer.current?.close()}>Close menu</button></div>
        <nav aria-label="Menu"><ul className="text-lg"><Links items={[...NAV, ...MORE]} className={row} /><li><SignOut className={row} /></li></ul></nav>
      </dialog>
      <main id="content" tabIndex={-1} className="mx-auto w-full max-w-7xl px-4 py-6 outline-none sm:px-6 sm:py-8">{content}</main>
      {creating && <NewProduction onClose={() => setCreating(false)} onCreated={(p) => { select(p.id); setCreating(false); }} />}
    </>
  );
}
