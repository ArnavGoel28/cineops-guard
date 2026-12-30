import type { Metadata } from "next";
import { Dailies } from "./Dailies";

export const metadata: Metadata = { title: "Dailies" };

export default function Page() {
  return <Dailies />;
}
