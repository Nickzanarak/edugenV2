"use client";
// เปลี่ยนหน้าแล้วขึ้นบนสุดเสมอ (ยกเว้นกดย้อนกลับ / ไปข้างหน้าของเบราว์เซอร์ ให้เบราว์เซอร์จัดเอง)
// เหตุ: Next เลื่อนให้เฉพาะเมื่อต้นหน้าใหม่อยู่นอกจอ · ถ้าหน้าใหม่สูงเกินจอนิดเดียว ตำแหน่งเลื่อนเดิมถูกตัดเหลือ 30–40px
//       ต้นหน้ายัง "อยู่ในจอ" Next จึงไม่เลื่อน แต่หัวข้อโดนแถบบน (sticky สูง 74px) บังครึ่งหนึ่ง (04 รอบ 4ข ปัญหาข้อ 3)
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

export function ScrollReset() {
  const pathname = usePathname();
  const last = useRef(pathname); // หน้าก่อนหน้า (เปิดหน้าครั้งแรก/รีเฟรช = ไม่เลื่อน)
  const popped = useRef(false); // เปลี่ยนหน้าครั้งนี้มาจากปุ่มย้อนกลับ / ไปข้างหน้า

  useEffect(() => {
    const onPop = () => { popped.current = true; };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    if (last.current === pathname) return;
    last.current = pathname;
    if (popped.current) {
      popped.current = false;
      return;
    }
    // "instant" ทับ scroll-behavior: smooth ของหน้า (ไม่ให้เห็นหน้าใหม่ไหลขึ้นไป)
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [pathname]);

  return null;
}
