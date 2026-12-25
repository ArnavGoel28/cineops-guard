"use client";

import { useEffect } from "react";
import { Button } from "@/components/ui";

export default function ErrorPage({ error, retry }: { error: Error & { digest?: string }; retry: () => void }) {
  useEffect(() => console.error(error), [error]);
  return (
    <main className="mx-auto max-w-lg px-5 py-24">
      <h1>This page stopped working</h1>
      <p className="mt-3 text-muted">
        Nothing you saved is lost. Try again, and if it keeps happening tell an admin
        {error.digest ? ` and give them this code: ${error.digest}` : ""}.
      </p>
      <Button className="mt-6" onClick={() => retry()}>Try again</Button>
    </main>
  );
}
