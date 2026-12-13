// เรื่องโน้ต: GET / PUT /documents/{docId}/note (หลังบ้าน app/history/ doc_router · 03 รอบ ฉ)
// โน้ตอยู่ใต้เอกสาร ลบเอกสาร = โน้ตหายด้วย · เก็บตามที่พิมพ์ (หลังบ้านไม่ตัดช่องว่าง)
import { useQuery } from "@tanstack/react-query";
import { api } from "@/shared/api/client";

export type DocNote = {
  content: string;
  /** ยังไม่เคยบันทึก = null */
  updatedAt: string | null;
};

/** เพดานความยาวโน้ต (หลังบ้าน NOTE_MAX_CHARS) */
export const NOTE_MAX_CHARS = 200_000;

/** หยุดพิมพ์กี่มิลลิวินาทีแล้วบันทึกเอง (เท่าหน้าเดิม 1.2 วิ · 03 รอบ ฉ) */
export const NOTE_SAVE_DELAY = 1200;

const path = (docId: string) => `/documents/${encodeURIComponent(docId)}/note`;

export function getNote(docId: string): Promise<DocNote> {
  return api<DocNote>(path(docId));
}

export function saveNote(docId: string, content: string): Promise<DocNote> {
  return api<DocNote>(path(docId), { method: "PUT", json: { content } });
}

export const noteKeys = { one: (docId: string) => ["note", docId] as const };

/**
 * โหลดโน้ตตอนเปิดแท็บ · ไม่จำข้ามการเปิดแท็บ (gcTime 0) และไม่โหลดซ้ำระหว่างเปิดอยู่
 * เพราะกล่องโน้ตเอาค่าตั้งต้นจากที่โหลดครั้งเดียว ถ้าโหลดใหม่กลางทางจะทับสิ่งที่กำลังพิมพ์
 */
export function useNote(docId: string) {
  return useQuery({ queryKey: noteKeys.one(docId), queryFn: () => getNote(docId), gcTime: 0, staleTime: Infinity });
}
