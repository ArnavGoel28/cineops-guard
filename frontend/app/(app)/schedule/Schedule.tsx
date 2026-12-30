"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CheckAllButton, CheckAllResult, useCheckAll } from "@/components/CheckAll";
import { SceneForm } from "@/components/SceneForm";
import { StripKey, Strips } from "@/components/film";
import { Button, Dialog, Input, PageHeader, Result, Select } from "@/components/ui";
import { plain, shootDay, statusOf, type Scene } from "@/lib/api";
import { useCan, useScenes } from "@/lib/hooks";

export function Schedule() {
  const router = useRouter();
  const can = useCan();
  const scenes = useScenes();
  const check = useCheckAll();
  const [adding, setAdding] = useState(false);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");

  return (
    <>
      <PageHeader title="Stripboard">
        {can("scene:write") && <Button look="secondary" onClick={() => setAdding(true)}>Add scene</Button>}
        <CheckAllButton check={check} />
      </PageHeader>
      <CheckAllResult check={check} />
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div className="grid grow grid-cols-2 gap-3 sm:max-w-md">
        <Input label="Find a scene" type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        <Select label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All</option><option value="blocked">Blocked</option><option value="unchecked">Not checked</option><option value="approved">Approved</option>
        </Select>
        </div>
        <StripKey />
      </div>
      <Result of={scenes} empty={<>No scenes yet. Add one, or start from a <Link className="link" href="/intake">script</Link>.</>}>
        {(all) => {
          const words = search.trim().toLowerCase();
          const shown = all.filter((s) => (!status || statusOf(s) === status)
            && [s.scene_number, s.header, s.location, plain(s.stunt_type), s.description].join(" ").toLowerCase().includes(words));
          const days = [...new Set(shown.map((s) => s.shoot_date))].sort((a, b) => (a ?? "9999").localeCompare(b ?? "9999"));
          const shootDays = [...new Set(all.map((s) => s.shoot_date).filter(Boolean))].sort();
          if (!shown.length) return <p className="text-muted">No scenes match.</p>;
          return <div className="space-y-7">{days.map((day) => <Day key={day} day={day} number={shootDays.indexOf(day) + 1} scenes={shown.filter((s) => s.shoot_date === day)} />)}</div>;
        }}
      </Result>
      {adding && <Dialog title="Add a scene" onClose={() => setAdding(false)}><SceneForm onSaved={(s) => router.push(`/scenes/${s.id}`)} /></Dialog>}
    </>
  );
}

function Day({ day, number, scenes }: { day: string | null; number: number; scenes: Scene[] }) {
  const blocked = scenes.filter((s) => statusOf(s) === "blocked").length;
  return (
    <section>
      <h2 className="slate-type mb-1.5 flex flex-wrap justify-between gap-x-6 rounded-sm bg-ink px-4 py-2.5 text-xl text-white ring-1 ring-line">
        <span>{day ? `Day ${number} · ${shootDay(day)}` : "Not scheduled"}</span>
        <span>{scenes.length} {scenes.length === 1 ? "scene" : "scenes"}{blocked > 0 && `, ${blocked} blocked`}</span>
      </h2>
      <Strips scenes={scenes} />
    </section>
  );
}
