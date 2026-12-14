// /bank  คลังข้อสอบ (02 §5.10 · ต้องเข้าสู่ระบบ)
import type { Metadata } from "next";
import { BankScreen } from "@/features/bank/BankScreen";
import { RequireAuth } from "@/shared/auth/RequireAuth";

export const metadata: Metadata = { title: "คลังข้อสอบ | EduGen" };

export default function BankPage() {
  return (
    <RequireAuth>
      <BankScreen />
    </RequireAuth>
  );
}
