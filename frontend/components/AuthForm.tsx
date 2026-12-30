"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";
import type { Me } from "@/lib/api";
import { Button, ErrorNote } from "./ui";

export function AuthPage({ title, children }: { title: string; children: ReactNode }) {
  return <div className="mx-auto my-12 max-w-sm overflow-hidden rounded-sm border border-line bg-surface sm:my-20"><div className="clapper h-5" aria-hidden /><div className="p-6"><h1 className="mb-6">{title}</h1>{children}</div></div>;
}

/** Submits, then opens the app as the person the server says is signed in. */
export function SignInForm({ submit, label, next, children }: {
  submit: (form: FormData) => Promise<Me>; label: string; next: string; children: ReactNode;
}) {
  const router = useRouter();
  const client = useQueryClient();
  const action = useMutation({
    mutationFn: submit,
    onSuccess: (me) => {
      client.clear();
      client.setQueryData(["me"], me);
      router.replace(next);
    },
  });
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); action.mutate(new FormData(e.currentTarget)); }}>
      {children}
      <ErrorNote error={action.error} />
      <Button type="submit" className="w-full" busy={action.isPending || action.isSuccess}>{label}</Button>
    </form>
  );
}
