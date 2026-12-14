// /login?next=… หน้าเข้าสู่ระบบ / สมัคร
import type { Metadata } from "next";
import { Suspense } from "react";
import { LoginScreen } from "@/features/account/LoginScreen";

export const metadata: Metadata = { title: "เข้าสู่ระบบ | EduGen" };

export default function LoginPage() {
  // LoginScreen อ่าน ?next= (useSearchParams) จึงต้องมี Suspense ครอบ
  return (
    <Suspense>
      <LoginScreen />
    </Suspense>
  );
}
