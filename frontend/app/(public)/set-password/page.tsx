import type { Metadata } from "next";
import { SetPassword } from "./SetPassword";

export const metadata: Metadata = { title: "Choose a password" };

export default function Page() {
  return <SetPassword />;
}
