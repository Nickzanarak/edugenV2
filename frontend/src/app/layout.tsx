// โครงหน้าหลักของทุกหน้า: แถบบน + ตัวเลื่อนขึ้นบนสุดเมื่อเปลี่ยนหน้า + ตัวกลางของ React Query / ล็อกอิน
// (รอบ 4ค: ลบหน้าเว็บเดิม /old แล้ว จึงย้ายจากกลุ่ม (new) ขึ้นมาเป็น src/app ปกติ)
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { ScrollReset } from "@/shared/layout/ScrollReset";
import { TopBar } from "@/shared/layout/TopBar";
import { Providers } from "@/shared/Providers";
import { bodyFont, headFont } from "@/shared/styles/fonts";
import "@/shared/styles/globals.css";

export const metadata: Metadata = {
  title: "EduGen",
  description: "อัปโหลดชีท แล้วได้ทั้งสรุป ข้อสอบ และถาม-ตอบจากเอกสารของคุณ",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="th" className={`${headFont.variable} ${bodyFont.variable}`}>
      <body>
        <Providers>
          <TopBar />
          <ScrollReset />
          {children}
        </Providers>
      </body>
    </html>
  );
}
