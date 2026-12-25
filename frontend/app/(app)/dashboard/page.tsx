import type { Metadata } from "next";
import { Dashboard } from "./Dashboard";

export const metadata: Metadata = { title: "Call sheet" };

export default function Page() {
  return <Dashboard />;
}
