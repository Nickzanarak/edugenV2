// เรื่องถาม-ตอบของเอกสาร: /documents/{docId}/qa (หลังบ้าน app/qa/doc_qa.py · 03 รอบ จ)
// - GET = ทุกข้อเรียงเก่า → ใหม่ · POST {question} = ถาม 1 ข้อ รอคำตอบในคำขอเดียว (ปกติ 9–17 วิ ช้าสุดราว 200 วิ)
// - ไม่สำเร็จ = หลังบ้านไม่บันทึกอะไร · ไม่มีลบทีละข้อ ไม่มีเริ่มเรื่องใหม่ (02 §5.8)
// - หลังบ้านไม่กันการถามซ้อน → หน้าเว็บต้องปิดปุ่มถามระหว่างรอ (ไม่งั้นข้อหลังไม่เห็นข้อแรกในบทสนทนา)
import { useQuery } from "@tanstack/react-query";
import { api } from "@/shared/api/client";

export type QaItem = {
  id: string;
  question: string;
  /** markdown (ตัวหนา รายการ) */
  answer: string;
  /** "หน้า 3, 5" · "" = ไม่มีบรรทัดที่มา (ตอบไม่พบ / ข้อความพิมพ์เอง) */
  source: string;
  createdAt: string | null;
};

/** เพดานความยาวคำถาม (หลังบ้าน QUESTION_MAX_CHARS) */
export const QUESTION_MAX = 2000;

/** รอนานเกินนี้ (มิลลิวินาที) แล้วบอก "อาจใช้เวลานานขึ้น" (02 Q2 / Q5) */
export const SLOW_AFTER_MS = 8000;

/** คำที่หลังบ้านใช้ขึ้นต้นคำตอบตอนหาไม่เจอ (doc_qa.NOT_FOUND) */
const NOT_FOUND = "ไม่พบในเนื้อหาที่ให้มา";

/** ตอบไม่พบ = ป้ายเส้นประ "ไม่พบในเอกสาร" (ตรงกับ doc_qa.is_not_found) */
export function isNotFound(answer: string): boolean {
  return answer.trim().startsWith(NOT_FOUND);
}

/** คำตอบไม่พบที่มีแค่ "ไม่พบในเนื้อหาที่ให้มา" ไม่มีอะไรต่อ → ป้ายบอกแล้ว ไม่ต้องพิมพ์ซ้ำ */
export function isBareNotFound(answer: string): boolean {
  return isNotFound(answer) && answer.trim().slice(NOT_FOUND.length).replace(/^[\s.。:：,]+/, "") === "";
}

const path = (docId: string) => `/documents/${encodeURIComponent(docId)}/qa`;

export function getQa(docId: string): Promise<{ items: QaItem[] }> {
  return api<{ items: QaItem[] }>(path(docId));
}

export function askQa(docId: string, question: string): Promise<QaItem> {
  return api<QaItem>(path(docId), { method: "POST", json: { question } });
}

// ไม่ขึ้นต้นด้วย "documents" (invalidate รายการเอกสารจะลากที่จำของถาม-ตอบไปด้วย)
export const qaKeys = { one: (docId: string) => ["qa", docId] as const };

export function useQa(docId: string) {
  return useQuery({ queryKey: qaKeys.one(docId), queryFn: () => getQa(docId) });
}
