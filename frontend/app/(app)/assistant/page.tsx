import type { Metadata } from "next";
import { Assistant } from "./Assistant";

export const metadata: Metadata = { title: "Assistant" };

export default function Page() {
  return <Assistant />;
}
