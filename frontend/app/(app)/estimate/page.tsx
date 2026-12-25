import type { Metadata } from "next";
import { EstimateScreen } from "./EstimateScreen";

export const metadata: Metadata = { title: "Box-office estimate" };

export default function Page() {
  return <EstimateScreen />;
}
