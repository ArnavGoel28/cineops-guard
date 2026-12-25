import type { Metadata } from "next";
import { Intake } from "./Intake";

export const metadata: Metadata = { title: "Script intake" };

export default function Page() {
  return <Intake />;
}
