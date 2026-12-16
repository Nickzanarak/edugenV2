"use client";
// แถบบนทุกหน้า (02 §5.1): โลโก้ (กลับหน้าแรก) · เอกสารของฉัน · คลังข้อสอบ · ความก้าวหน้า (05-plan07 ข้อ 6.2) · วงกลมชื่อย่อ + "ออกจากระบบ"
// ยังไม่เข้าสู่ระบบ = ไม่มีเมนู มีปุ่ม "เข้าสู่ระบบ" แทน · หน้าเข้าสู่ระบบมีแค่โลโก้ + "กลับหน้าแรก"
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "../auth/AuthProvider";
import { ButtonLink } from "../ui/Button";
import { Mark } from "../ui/Mark";

function whoOf(email: string | null, uid: string): string {
  return email ? email.split("@")[0] : uid;
}

export function TopBar() {
  const pathname = usePathname() || "/";
  const { session, ready, signOut } = useAuth();
  const onLogin = pathname === "/login";
  const current = (prefix: string) => (pathname === prefix || pathname.startsWith(`${prefix}/`) ? "page" : undefined);

  return (
    <header className="sticky top-0 z-20 bg-white border-b-2 border-soft">
      {/* จอเล็ก: เมนู 3 ปุ่มไม่พอบรรทัดเดียว → แถวบน โลโก้ + ออกจากระบบ · แถวล่าง เมนู (ไม่ให้หน้ากว้างเกินจอ) */}
      <div className="max-w-bar mx-auto h-18 flex items-center gap-9 px-7 max-md:gap-4 max-md:px-4.5 max-sm:h-auto max-sm:flex-wrap max-sm:gap-y-0 max-sm:pt-2.5">
        <Link className="font-head font-semibold text-3xl tracking-[.01em]" href="/" aria-label="EduGen หน้าแรก">
          <Mark delay={150}>EduGen</Mark>
        </Link>

        {onLogin ? (
          <ButtonLink size="sm" href="/" className="ml-auto">กลับหน้าแรก</ButtonLink>
        ) : session ? (
          <>
            <nav className="flex gap-2 h-full max-sm:order-last max-sm:w-full max-sm:h-12 max-sm:gap-1" aria-label="เมนูหลัก">
              <Link className={NAV} href="/docs" aria-current={current("/docs")}>เอกสารของฉัน</Link>
              <Link className={NAV} href="/bank" aria-current={current("/bank")}>คลังข้อสอบ</Link>
              <Link className={NAV} href="/progress" aria-current={current("/progress")}>ความก้าวหน้า</Link>
            </nav>
            <div className="ml-auto flex items-center gap-3">
              <span className="size-10 rounded-full grid place-items-center bg-sky border-2 border-sky-dk font-head font-semibold" aria-hidden="true">
                {whoOf(session.email, session.uid).charAt(0).toUpperCase()}
              </span>
              <span className="max-sm:hidden">{whoOf(session.email, session.uid)}{session.demo && " (ทดลอง)"}</span>
              <button type="button" className="px-1 py-1.5 cursor-pointer underline underline-offset-4 font-medium" onClick={() => void signOut()}>
                ออกจากระบบ
              </button>
            </div>
          </>
        ) : ready ? (
          <ButtonLink tone="blue" size="sm" href={`/login?next=${encodeURIComponent(pathname)}`} className="ml-auto">
            เข้าสู่ระบบ
          </ButtonLink>
        ) : null}
      </div>
    </header>
  );
}

// เมนูหลัก: หน้าที่อยู่มีขีดดำใต้ (aria-current) ไม่ใช้สีอย่างเดียว
const NAV =
  "flex items-center px-3.5 max-sm:px-2 -mb-0.5 border-b-4 border-transparent font-head font-medium " +
  "hover:bg-wash aria-[current=page]:border-ink";
