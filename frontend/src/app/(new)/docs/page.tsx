// /docs  เอกสารของฉัน (ต้องเข้าสู่ระบบ)
import type { Metadata } from "next";
import { DocsScreen } from "@/features/documents/DocsScreen";
import { RequireAuth } from "@/shared/auth/RequireAuth";

export const metadata: Metadata = { title: "เอกสารของฉัน | EduGen" };

export default function DocsPage() {
  return (
    <RequireAuth>
      <DocsScreen />
    </RequireAuth>
  );
}
