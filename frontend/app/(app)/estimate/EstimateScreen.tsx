"use client";

import { useMutation } from "@tanstack/react-query";
import { Button, Checkbox, ErrorNote, Input, PageHeader, Select } from "@/components/ui";
import { api } from "@/lib/api";

type Estimate = {
  predicted_revenue_usd: number; predicted_roi_multiple: number; roi_category: string; revenue_range_min: number; revenue_range_max: number;
  feature_drivers: { feature: string; impact_formatted: string }[];
};
const GENRES = ["Action", "Adventure", "Comedy", "Drama", "Horror", "Science Fiction", "Thriller"];
const MONTHS = Array.from({ length: 12 }, (_, i) => new Date(2000, i).toLocaleDateString("en", { month: "long" }));
const dollars = (n: number) => `$${(n / 1e6).toLocaleString(undefined, { maximumFractionDigits: 1 })}M`;

export function EstimateScreen() {
  const estimate = useMutation({ mutationFn: (body: object) => api<Estimate>("/analytics/predict-roi", "POST", body) });
  const result = estimate.data;
  return (
    <>
      <PageHeader title="Box-office estimate" note="A fixed formula with hand-picked weights. It has not been tested against real box-office results, so do not use it to make a financial decision." />
      <div className="grid gap-10 lg:grid-cols-2">
        <form className="space-y-4" onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          estimate.mutate({
            budget: Number(f.get("budget")) * 1e6, release_month: Number(f.get("month")), runtime: Number(f.get("runtime")), genres: f.getAll("genres"),
            is_franchise: f.has("franchise"), stunt_count: Number(f.get("stunts")), has_high_impact_stunt: f.has("high_impact"),
            director_tier: f.get("director"), lead_cast_tier: f.get("cast"), production_company_tier: f.get("studio"),
          });
        }}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Budget (million USD)" name="budget" type="number" min={0.01} max={2000} step="any" defaultValue={50} required />
            <Input label="Runtime (minutes)" name="runtime" type="number" min={30} max={300} defaultValue={110} required />
            <Select label="Release month" name="month" defaultValue="6">{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</Select>
            <Input label="Stunt scenes" name="stunts" type="number" min={0} max={1000} defaultValue={2} required />
            <Select label="Director" name="director" defaultValue="mid_tier"><option value="top_tier">Top tier</option><option value="mid_tier">Mid tier</option><option value="indie">Indie</option><option value="debut">Debut</option></Select>
            <Select label="Lead cast" name="cast" defaultValue="established"><option value="superstar">Superstar</option><option value="established">Established</option><option value="rising">Rising</option><option value="unknown">Unknown</option></Select>
            <Select label="Studio" name="studio" defaultValue="major_studio"><option value="major_studio">Major</option><option value="mid_major">Mid-major</option><option value="indie">Independent</option></Select>
          </div>
          <fieldset><legend className="text-sm font-medium">Genres</legend>
            <div className="grid grid-cols-2 gap-x-4 sm:grid-cols-3">{GENRES.map((g) => <Checkbox key={g} label={g} name="genres" value={g} defaultChecked={g === "Action"} />)}</div>
          </fieldset>
          <Checkbox label="Part of a franchise" name="franchise" />
          <Checkbox label="Includes a high-impact stunt" name="high_impact" />
          <ErrorNote error={estimate.error} />
          <Button type="submit" busy={estimate.isPending}>Estimate</Button>
        </form>
        <section aria-live="polite">
          {result ? (
            <div className="space-y-5">
              <div><p className="text-muted">Worldwide gross</p><p className="text-4xl font-semibold">{dollars(result.predicted_revenue_usd)}</p>
                <p className="mt-1 text-muted">Between {dollars(result.revenue_range_min)} and {dollars(result.revenue_range_max)}. {result.predicted_roi_multiple.toFixed(2)} times the budget ({result.roi_category.toLowerCase()}).</p></div>
              <table><caption className="pb-2 text-left font-semibold">What moved it most</caption>
                <tbody>{result.feature_drivers.map((d) => <tr key={d.feature}><th scope="row" className="text-[0.9375rem] font-normal text-fg">{d.feature}</th><td className="text-right font-mono">{d.impact_formatted}</td></tr>)}</tbody></table>
            </div>
          ) : <p className="text-muted">Fill in the film to see an estimate.</p>}
        </section>
      </div>
    </>
  );
}
