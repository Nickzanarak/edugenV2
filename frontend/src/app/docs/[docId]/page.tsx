// /docs/[docId] เปล่า ๆ → พาไปแท็บสรุป
import { redirect } from "next/navigation";

export default async function DocIndexPage({ params }: { params: Promise<{ docId: string }> }) {
  const { docId } = await params;
  redirect(`/docs/${encodeURIComponent(docId)}/summary`);
}
