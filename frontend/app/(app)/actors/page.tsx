import type { Metadata } from "next";
import { Cast } from "./Cast";

export const metadata: Metadata = { title: "Cast" };

export default function Page() {
  return <Cast />;
}
