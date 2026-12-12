// ฟอนต์ไทย 2 ตัว (02 §4.3) · next/font เก็บไฟล์ฟอนต์ไปกับเว็บตอน build
// เปิดหน้าแล้วไม่ต้องเรียก Google · เน็ตห้องสอบช้าก็ยังได้ฟอนต์ไทยถูก
import { IBM_Plex_Sans_Thai_Looped, Mitr } from "next/font/google";

// หัวข้อ ปุ่ม ป้าย ตัวเลขคะแนน: หัวกลมมน เส้นหนาเท่ากัน อ่านจากหลังห้องได้
export const headFont = Mitr({
  weight: ["400", "500", "600"],
  subsets: ["thai", "latin"],
  variable: "--font-mitr",
  display: "swap",
});

// เนื้อหา คำอธิบาย ช่องกรอก: ไทยมีหัว อ่านข้อความยาวสบายตา
export const bodyFont = IBM_Plex_Sans_Thai_Looped({
  weight: ["400", "500", "600"],
  subsets: ["thai", "latin"],
  variable: "--font-plex",
  display: "swap",
});
