"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { useJob } from "@/lib/hooks";
import { ErrorNote } from "./ui";

/** Follows one background job and refreshes the page's data when it finishes. */
export function JobProgress({ id, working }: { id: string | undefined; working: string }) {
  const { data: job, error } = useJob<{ panels_requested?: number; panels_generated?: number }>(id);
  const client = useQueryClient();
  const status = job?.status;
  useEffect(() => {
    if (status === "complete" || status === "failed") {
      client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "job" });
    }
  }, [status, client]);
  if (!id) return null;
  if (error) return <ErrorNote error={error} />;
  if (status === "failed") return <ErrorNote error={job?.error} />;
  if (status === "complete") {
    const { panels_requested: asked, panels_generated: made } = job?.result ?? {};
    return <p role="status">{Number(made) < Number(asked) ? `Done, but only ${made} of ${asked} panels could be generated.` : "Done."}</p>;
  }
  return <p role="status" className="text-muted">{working} You can leave this page; it keeps running.</p>;
}
