// แปลงรหัส error (detail.code ของคำขอ หรือ job.errorCode ของงานเบื้องหลัง) เป็นข้อความไทย
// ตาราง code อยู่ใน docs/redesign/03-backend-notes.md แต่ละรอบ · แต่ละหน้ามีข้อความเฉพาะของตัวเองส่งมาใน `own`
// ไม่ใช้ข้อความ message ที่หลังบ้านส่งมาตรง ๆ เพราะแต่ละหน้าต้องบอกเหตุต่างกัน (02 §6.1)
import { errorCode } from "./client";

/** ข้อความกลาง ใช้เมื่อหน้านั้นไม่ได้ตั้งข้อความของตัวเอง */
const COMMON: Record<string, string> = {
  network: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ตรวจสอบอินเทอร์เน็ตแล้วลองใหม่",
  unauthorized: "ต้องเข้าสู่ระบบก่อน หรือการเข้าสู่ระบบหมดอายุแล้ว",
  db_unavailable: "ฐานข้อมูลยังไม่พร้อม รอสักครู่แล้วลองใหม่",
  not_found: "ไม่พบเอกสารนี้ อาจถูกลบไปแล้ว",
  save_failed: "บันทึกไม่สำเร็จ ลองใหม่อีกครั้ง",
  list_failed: "ดึงรายการไม่สำเร็จ ลองใหม่อีกครั้ง",
  load_failed: "โหลดข้อมูลไม่สำเร็จ ลองใหม่อีกครั้ง",
  delete_failed: "ลบไม่สำเร็จ ลองใหม่อีกครั้ง",
  bad_request: "ข้อมูลที่ส่งไม่ถูกต้อง",
  // งานเบื้องหลัง (สรุป · ข้อสอบ) — รอบ 4ข ใช้
  ai_failed: "เชื่อมต่อ AI ไม่สำเร็จ",
  job_timeout: "ทำนานเกิน 10 นาที",
  document_corrupt: "อ่านเนื้อหาเอกสารไม่ได้ ลองใหม่คงไม่หาย ลองลบแล้วอัปโหลดใหม่",
};

export const FALLBACK_TEXT = "เกิดข้อผิดพลาด ลองใหม่อีกครั้ง";

/** ข้อความไทยของ error · `own` = ข้อความเฉพาะหน้านั้น (ชนะข้อความกลาง) */
export function errorText(errOrCode: unknown, own: Record<string, string> = {}): string {
  const code = typeof errOrCode === "string" ? errOrCode : errorCode(errOrCode);
  if (code.startsWith("http_5")) return own.server ?? "เซิร์ฟเวอร์ขัดข้อง ลองใหม่อีกครั้ง";
  return own[code] ?? COMMON[code] ?? FALLBACK_TEXT;
}
