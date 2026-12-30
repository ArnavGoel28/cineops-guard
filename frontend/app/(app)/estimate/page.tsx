import type { Metadata } from "next";
import { EstimateScreen } from "./EstimateScreen";

export const metadata: Metadata = { title: "Box office" };

export default function Page() {
  return <EstimateScreen />;
}
