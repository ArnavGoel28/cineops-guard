import type { Metadata } from "next";
import { SceneView } from "./SceneView";

export const metadata: Metadata = { title: "Scene" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  return <SceneView id={(await params).id} />;
}
