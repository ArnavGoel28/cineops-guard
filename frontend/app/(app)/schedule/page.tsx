import type { Metadata } from "next";
import { Schedule } from "./Schedule";

export const metadata: Metadata = { title: "Stripboard" };

export default function Page() {
  return <Schedule />;
}
