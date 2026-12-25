"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useId, useRef, useState, type ComponentProps, type ReactNode } from "react";
import type { Status } from "@/lib/api";

const BUTTON = {
  primary: "bg-accent text-on-accent border-accent hover:bg-accent/85",
  secondary: "border-control bg-surface hover:bg-raised",
  danger: "border-blocked text-blocked hover:bg-blocked/10",
};

export function Button({ look = "primary", busy = false, className = "", children, ...props }:
  ComponentProps<"button"> & { look?: keyof typeof BUTTON; busy?: boolean }) {
  return (
    <button type="button" {...props} disabled={props.disabled || busy} aria-busy={busy || undefined}
      className={`inline-flex min-h-10 items-center justify-center rounded-sm border px-3.5 py-1.5 text-sm font-medium transition-colors disabled:opacity-50 pointer-coarse:min-h-11 ${BUTTON[look]} ${className}`}>
      {busy ? "Working…" : children}
    </button>
  );
}

/** Label, control, hint and error, tied together for screen readers. */
export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: (id: { id: string; "aria-describedby"?: string }) => ReactNode }) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">{label}</label>
      {children({ id, "aria-describedby": hint ? `${id}-hint` : undefined })}
      {hint && <p id={`${id}-hint`} className="mt-1 text-sm text-muted">{hint}</p>}
    </div>
  );
}

export function Input({ label, hint, className = "", ...props }: ComponentProps<"input"> & { label: string; hint?: ReactNode }) {
  return <div className={className}><Field label={label} hint={hint}>{(id) => <input className="control" {...id} {...props} />}</Field></div>;
}

export function Textarea({ label, hint, ...props }: ComponentProps<"textarea"> & { label: string; hint?: ReactNode }) {
  return <Field label={label} hint={hint}>{(id) => <textarea className="control" rows={3} {...id} {...props} />}</Field>;
}

export function Select({ label, hint, className = "", ...props }: ComponentProps<"select"> & { label: string; hint?: ReactNode }) {
  return <div className={className}><Field label={label} hint={hint}>{(id) => <select className="control" {...id} {...props} />}</Field></div>;
}

export function Checkbox({ label, hint, ...props }: ComponentProps<"input"> & { label: string; hint?: ReactNode }) {
  return (
    <label className="flex min-h-10 items-start gap-2.5 py-1.5">
      <input type="checkbox" className="mt-0.5 size-4.5 shrink-0 accent-(--accent)" {...props} />
      <span>{label}{hint && <span className="block text-sm text-muted">{hint}</span>}</span>
    </label>
  );
}

const STATUS: Record<Status | "error", [string, string]> = {
  approved: ["Approved", "border-[#14532d] bg-[#14532d] text-white"],
  blocked: ["Blocked", "border-[#b3261a] bg-[#b3261a] text-white"],
  unchecked: ["Not checked", "border-dashed border-ink bg-int-day text-ink"],
  error: ["Check failed", "border-[#b3261a] bg-int-day text-[#b3261a]"],
};

export function StatusText({ status, className = "" }: { status: Status | "error"; className?: string }) {
  const [label, colour] = STATUS[status];
  return <span className={`slate-type inline-block w-fit whitespace-nowrap rounded-sm border px-2 py-1 ${colour} ${className}`}>{label}</span>;
}

export function ErrorNote({ error, retry }: { error: unknown; retry?: () => void }) {
  if (!error) return null;
  return (
    <div role="alert" className="rounded-sm border border-blocked px-3 py-2 text-sm">
      <span className="font-semibold text-blocked">Problem: </span>
      {error instanceof Error ? error.message : String(error)}
      {retry && <button type="button" className="link ml-2" onClick={retry}>Try again</button>}
    </div>
  );
}

export function Loading({ rows = 4 }: { rows?: number }) {
  return (
    <div role="status" className="space-y-3 py-2">
      <span className="sr-only">Loading</span>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="h-9 rounded-sm bg-raised motion-safe:animate-pulse" style={{ width: `${96 - (i % 3) * 14}%` }} />
      ))}
    </div>
  );
}

/** Loading, error and empty states for one query, so no page forgets one. */
export function Result<T>({ of, empty, children }: {
  of: { data?: T; error: unknown; isPending: boolean; refetch: () => unknown }; empty?: ReactNode; children: (data: T) => ReactNode;
}) {
  if (of.data === undefined) return of.error ? <ErrorNote error={of.error} retry={() => of.refetch()} /> : <Loading />;
  if (empty && Array.isArray(of.data) && of.data.length === 0) return <div className="rounded-sm border border-dashed border-control px-5 py-12 text-center text-muted">{empty}</div>;
  return <>{of.error ? <ErrorNote error={of.error} retry={() => of.refetch()} /> : null}{children(of.data)}</>;
}

export function PageHeader({ title, children, note }: { title: ReactNode; note?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
      <div className="min-w-0 max-w-3xl"><h1>{title}</h1>{note && <p className="mt-1.5 text-muted">{note}</p>}</div>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </header>
  );
}

/** The native element brings the focus trap, Escape and an inert background. */
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog ref={ref} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); onClose(); }}
      className="m-auto max-h-[92dvh] w-[min(44rem,calc(100vw-1.5rem))] overflow-y-auto rounded-sm border border-line bg-surface p-5 text-fg sm:p-6">
      <div className="mb-4 flex items-start justify-between gap-4">
        <h2 id={id}>{title}</h2>
        <button type="button" className="link -my-2 py-2 text-sm" onClick={onClose}>Close</button>
      </div>
      {children}
    </dialog>
  );
}

/** A button whose action needs a second, clearly worded press. */
export function ConfirmButton({ label, title, body, confirm, action, look = "secondary" }: {
  label: string; title: string; body: ReactNode; confirm: string; look?: keyof typeof BUTTON;
  action: { mutate: (input: void, options: { onSuccess: () => void }) => void; isPending: boolean; error: unknown; reset: () => void };
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button look={look} onClick={() => { action.reset(); setOpen(true); }}>{label}</Button>
      {open && (
        <Dialog title={title} onClose={() => setOpen(false)}>
          <div className="space-y-4">
            <div>{body}</div>
            <ErrorNote error={action.error} />
            <div className="flex flex-wrap gap-2">
              <Button look="danger" busy={action.isPending} onClick={() => action.mutate(undefined, { onSuccess: () => setOpen(false) })}>{confirm}</Button>
              <Button look="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            </div>
          </div>
        </Dialog>
      )}
    </>
  );
}

/** Tabs that are links, so each one has an address and the back button works. */
export function TabLinks({ tabs, label }: { tabs: [string, string][]; label: string }) {
  const path = usePathname();
  const current = useTab(tabs);
  return (
    <nav aria-label={label} className="mb-6 flex gap-5 overflow-x-auto overflow-y-hidden border-b border-line">
      {tabs.map(([key, name]) => (
        <Link key={key} href={`${path}?tab=${key}`} scroll={false} aria-current={key === current ? "page" : undefined}
          className="whitespace-nowrap border-b-2 border-transparent py-2.5 text-muted hover:text-fg aria-[current]:border-accent aria-[current]:font-medium aria-[current]:text-accent">
          {name}
        </Link>
      ))}
    </nav>
  );
}

export function useTab(tabs: [string, string][]) {
  const wanted = useSearchParams().get("tab");
  return tabs.some(([key]) => key === wanted) ? wanted! : tabs[0][0];
}
