// โครงหน้าหลักของหน้าเว็บใหม่ (ทุกหน้า ยกเว้น /old ที่เป็นหน้าเว็บเดิม)
// (new) กับ (old) เป็น "กลุ่มที่อยู่หน้า" ของ Next: ชื่อในวงเล็บไม่อยู่ใน URL · แต่ละกลุ่มมีโครงหน้าหลักของตัวเอง
// สีมืดของหน้าเดิมจึงไม่ปนกับธีมขาว · ลบ (old) ในรอบ 4ค แล้วกลุ่มนี้ย้ายขึ้นไปเป็น src/app ปกติได้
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
