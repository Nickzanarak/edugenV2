// ข้อความกล่องพังของหน้ารออัปโหลด (02 §5.3) ตาม detail.code ของ POST /documents (ตาราง error รอบ ข)
// กล่องเดียวกันทุกเหตุ เปลี่ยนแค่หัวข้อและเหตุ · ทุกกรณียังไม่มีอะไรถูกบันทึก (หลังบ้านเขียนทีเดียวตอนจบ)
// บรรทัด "ยังไม่มีอะไรถูกบันทึก" อยู่ในกล่อง (UploadFailed) ไม่ต้องใส่ในแต่ละข้อความ
import { errorCode } from "@/shared/api/client";

export type UploadErrorView = { tag: string; title: string; body: string };

export function uploadErrorView(err: unknown, kind: "pdf" | "text", name: string): UploadErrorView {
  const code = errorCode(err);
  const pdf = kind === "pdf";
  const tag = pdf ? "อ่านไฟล์ไม่สำเร็จ" : "สร้างเอกสารไม่สำเร็จ";
  switch (code) {
    case "pdf_unreadable":
      return { tag, title: `เปิดไฟล์ “${name}” ไม่ได้`, body: `ไฟล์อาจเสียหรือตั้งรหัสผ่านไว้ ลองเปิดไฟล์ในเครื่องก่อน แล้วอัปโหลดใหม่` };
    case "pdf_no_text":
      return { tag, title: `ไม่พบข้อความในไฟล์ “${name}”`, body: `ไฟล์นี้อาจเป็นภาพสแกนที่ไม่มีตัวอักษรให้อ่าน ลองใช้ไฟล์อื่น หรือพิมพ์เนื้อหาเอง` };
    case "too_many_pages":
      return { tag, title: `ไฟล์ “${name}” ยาวเกิน 500 หน้า`, body: `แบ่งไฟล์ให้สั้นลง แล้วอัปโหลดทีละส่วน` };
    case "file_too_large":
      return { tag, title: `ไฟล์ “${name}” ใหญ่เกิน 50 MB`, body: `ลดขนาดไฟล์ หรือแบ่งเป็นหลายไฟล์ แล้วอัปโหลดใหม่` };
    case "not_pdf":
      return { tag, title: `“${name}” ไม่ใช่ไฟล์ PDF`, body: `เลือกได้เฉพาะไฟล์ PDF` };
    case "text_too_long":
      return { tag, title: "ข้อความยาวเกิน 750,000 ตัวอักษร", body: `ตัดข้อความให้สั้นลง แล้วสร้างเอกสารใหม่` };
    case "text_empty":
      return { tag, title: "ยังไม่มีข้อความ", body: "พิมพ์หรือวางเนื้อหาก่อน แล้วกดสร้างเอกสาร" };
    case "save_failed":
      return { tag: "บันทึกเอกสารไม่สำเร็จ", title: "เก็บเอกสารลงระบบไม่สำเร็จ", body: `อ่านเนื้อหาได้แล้ว แต่บันทึกไม่สำเร็จ ลองใหม่อีกครั้ง` };
    case "network":
      return { tag: "เชื่อมต่อไม่สำเร็จ", title: pdf ? "ส่งไฟล์ไม่สำเร็จ" : "ส่งข้อความไม่สำเร็จ", body: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ตรวจสอบอินเทอร์เน็ตแล้วลองใหม่" };
    case "db_unavailable":
      return { tag, title: "ฐานข้อมูลยังไม่พร้อม", body: `รอสักครู่แล้วลองใหม่` };
    default:
      return { tag, title: "เกิดข้อผิดพลาด", body: `ลองใหม่อีกครั้ง` };
  }
}
