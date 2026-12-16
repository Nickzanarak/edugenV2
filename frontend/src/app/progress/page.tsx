// /progress  ความก้าวหน้า (ต้องเข้าสู่ระบบ · 05-plan07 ข้อ 6.2)
import type { Metadata } from "next";
import { ProgressScreen } from "@/features/progress/ProgressScreen";
import { RequireAuth } from "@/shared/auth/RequireAuth";

export const metadata: Metadata = { title: "ความก้าวหน้า | EduGen" };

export default function ProgressPage() {
  return (
    <RequireAuth>
      <ProgressScreen />
    </RequireAuth>
  );
}
