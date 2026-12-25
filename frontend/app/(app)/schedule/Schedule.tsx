"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CheckAllButton, CheckAllResult, useCheckAll } from "@/components/CheckAll";
import { SceneForm } from "@/components/SceneForm";
import { Button, Dialog, Input, PageHeader, Result, Select, StatusText } from "@/components/ui";
import { plain, shootDay, statusOf, type Scene } from "@/lib/api";
import { useCan, useProduction, useScenes } from "@/lib/hooks";

export function Schedule() {
  const production = useProduction();
  const router = useRouter();
  const can = useCan();
  const scenes = useScenes();
  const check = useCheckAll();
  const [adding, setAdding] = useState(false);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");

  return (
    <>
      <PageHeader title="Schedule" note={production.name}>
        {can("scene:write") && <Button look="secondary" onClick={() => setAdding(true)}>Add scene</Button>}
        <CheckAllButton check={check} />
      </PageHeader>
      <CheckAllResult check={check} />
      <div className="mb-6 grid max-w-xl gap-4 sm:grid-cols-2">
        <Input label="Find a scene" type="search" value={search} onChange={(e) => setSearch(e.target.value)} />
        <Select label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All</option><option value="blocked">Blocked</option><option value="unchecked">Not checked</option><option value="approved">Approved</option>
        </Select>
      </div>
      <Result of={scenes} empty={<>No scenes yet. Add one, or start from a <Link className="link" href="/intake">script</Link>.</>}>
        {(all) => {
          const words = search.trim().toLowerCase();
          const shown = all.filter((s) => (!status || statusOf(s) === status)
            && [s.scene_number, s.header, s.location, plain(s.stunt_type), s.description].join(" ").toLowerCase().includes(words));
          const days = [...new Set(shown.map((s) => s.shoot_date))].sort((a, b) => (a ?? "9999").localeCompare(b ?? "9999"));
          if (!shown.length) return <p className="text-muted">No scenes match.</p>;
          return <div className="space-y-9">{days.map((day) => <Day key={day} day={day} scenes={shown.filter((s) => s.shoot_date === day)} />)}</div>;
        }}
      </Result>
      {adding && <Dialog title="Add a scene" onClose={() => setAdding(false)}><SceneForm onSaved={(s) => router.push(`/scenes/${s.id}`)} /></Dialog>}
    </>
  );
}

function Day({ day, scenes }: { day: string | null; scenes: Scene[] }) {
  return (
    <table>
      <caption className="border-b border-control pb-2 text-left text-lg font-semibold">{shootDay(day)}</caption>
      <thead>
        <tr>
          <th scope="col" className="w-26">Scene</th><th scope="col">Slugline</th>
          <th scope="col" className="hidden w-36 md:table-cell">Stunt</th><th scope="col" className="hidden w-24 lg:table-cell">Wind</th>
          <th scope="col" className="w-26">Status</th>
        </tr>
      </thead>
      <tbody>
        {scenes.map((s) => (
          <tr key={s.id}>
            <td><Link href={`/scenes/${s.id}`} className="link font-mono break-words">{s.scene_number}</Link></td>
            <td>
              <span className="font-medium">{s.header || "No slugline"}</span>
              {s.location && <span className="block text-sm text-muted">{s.location}</span>}
              <span className="block text-sm text-muted md:hidden">{plain(s.stunt_type)}</span>
              {s.latest_violations.length > 0 && <span className="mt-1 block text-sm">{s.latest_violations.join(" ")}</span>}
            </td>
            <td className="hidden md:table-cell">{plain(s.stunt_type)}</td>
            <td className="hidden lg:table-cell">{s.forecast_wind_kmh === null ? <span className="text-muted">Not set</span> : `${s.forecast_wind_kmh} km/h`}</td>
            <td><StatusText status={statusOf(s)} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
