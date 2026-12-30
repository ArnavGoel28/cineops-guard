import type { Metadata } from "next";
import { RehearsalScreen } from "./RehearsalScreen";

export const metadata: Metadata = { title: "Rehearsal" };

export default function Page() {
  return <RehearsalScreen />;
}
