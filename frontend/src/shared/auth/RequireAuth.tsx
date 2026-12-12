"use client";
// ครอบหน้าที่ต้องเข้าสู่ระบบ (ทุกหน้ายกเว้นหน้าแรกและหน้าเข้าสู่ระบบ · 02 §5.1)
// เปิดลิงก์ตรงตอนยังไม่เข้าสู่ระบบ → พาไปหน้าเข้าสู่ระบบ แล้วกลับมาหน้าเดิม (?next=)
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { Skeleton } from "../ui/Skeleton";
import { useAuth } from "./AuthProvider";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { session, ready, isLeaving } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (ready && !session && !isLeaving(pathname || "/")) router.replace(`/login?next=${encodeURIComponent(pathname || "/")}`);
  }, [ready, session, router, pathname, isLeaving]);

  if (!ready || !session) {
    return (
      <main className="pt-5.5 pb-30" aria-busy="true" aria-label="กำลังตรวจการเข้าสู่ระบบ">
        <div className="wrap max-w-page grid gap-8.5">
          <Skeleton height={48} width="50%" />
          <Skeleton height={76} />
          <Skeleton height={76} />
        </div>
      </main>
    );
  }
  return <>{children}</>;
}
