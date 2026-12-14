// /docs/[docId]/…  หัวเอกสาร + 4 แท็บ ใช้ร่วมกันทุกแท็บ (ต้องเข้าสู่ระบบ)
import type { ReactNode } from "react";
import { DocShell } from "@/features/documents/DocShell";
import { RequireAuth } from "@/shared/auth/RequireAuth";

export default function DocLayout({ children }: { children: ReactNode }) {
  return (
    <RequireAuth>
      <DocShell>{children}</DocShell>
    </RequireAuth>
  );
}
