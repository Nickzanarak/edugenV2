// หน้าเว็บเดิม (ก่อนแชท 4) ย้ายมาอยู่ที่ /old ไว้เทียบตอนเช็กทั้งระบบ · เรียกทางเดิมของหลังบ้าน
// ลบทั้งกลุ่ม (old) + src/components hooks services ฯลฯ ในรอบ 4ค เมื่อเจ้าของสั่ง
import type { Metadata } from "next";
import { QueryProvider } from "@/components/providers/QueryProvider";
import { ToastProvider } from "@/components/ui/Toast";
import "./globals.css";

export const metadata: Metadata = {
  title: "EduGen (หน้าเดิม)",
  description: "สรุปเนื้อหา สร้างข้อสอบ และถาม-ตอบจากเอกสาร",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="th">
      <body className="antialiased">
        <QueryProvider>
          <ToastProvider>{children}</ToastProvider>
        </QueryProvider>
      </body>
    </html>
  );
}
