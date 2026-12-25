"use client";

import { api, type RunAll } from "@/lib/api";
import { useCan, useChange, useProduction } from "@/lib/hooks";
import { Button, ErrorNote } from "./ui";

export function useCheckAll() {
  const { id } = useProduction();
  return useChange(() => api<RunAll>(`/run-all-checks?production_id=${id}`, "POST"));
}

export function CheckAllButton({ check }: { check: ReturnType<typeof useCheckAll> }) {
  const can = useCan();
  return can("check:run") ? <Button busy={check.isPending} onClick={() => check.mutate()}>Check all scenes</Button> : null;
}

export function CheckAllResult({ check }: { check: ReturnType<typeof useCheckAll> }) {
  if (check.error) return <div className="mb-5"><ErrorNote error={check.error} /></div>;
  if (!check.data) return null;
  const { total, approved, blocked, error, results } = check.data;
  return (
    <div role="status" className="mb-5 border-y border-line py-3">
      Checked {total} {total === 1 ? "scene" : "scenes"}: {approved} approved, {blocked} blocked.
      {error > 0 && <> <span className="text-blocked">{error} could not be checked:</span> {results.filter((r) => r.status === "error").map((r) => r.scene_number).join(", ")}.</>}
    </div>
  );
}
