import type { Metadata } from "next";
import { Intake } from "./Intake";

export const metadata: Metadata = { title: "Script" };

export default function Page() {
  return <Intake />;
}
