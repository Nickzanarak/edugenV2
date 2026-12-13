// เรื่องคลังข้อสอบ: /bank/sets… (หลังบ้าน app/bank/sets_service.py · 03 รอบ ฉ)
// ช่วง 2 ของรอบ 4ข ใช้แค่ป๊อปอัป "เก็บข้อนี้ลงชุดไหน" (รายชื่อชุด · สร้างชุด · เก็บจากผลสอบ)
// หน้าคลัง / หน้าชุด / ส่งออก PDF เพิ่มในช่วง 3
import { api } from "@/shared/api/client";

export type BankSet = {
  setId: string;
  title: string;
  questionCount: number;
  /** "จาก N เอกสาร" */
  docCount: number;
  /** "เพิ่มเอง M ข้อ" */
  manualCount: number;
  createdAt: string | null;
  updatedAt: string | null;
  /** มีเฉพาะตอนถามด้วย ?docId=&qid= · true = ข้อนี้อยู่ในชุดแล้ว */
  hasQuestion?: boolean | null;
};

export const SET_TITLE_MAX = 200;

/** รายชื่อชุด (เรียงตามวันที่สร้าง) · ส่ง docId + qid มา = บอกว่าชุดไหนมีข้อนี้แล้ว */
export function listSets(check?: { docId: string; qid: string }): Promise<{ items: BankSet[] }> {
  const q = check ? `?docId=${encodeURIComponent(check.docId)}&qid=${encodeURIComponent(check.qid)}` : "";
  return api<{ items: BankSet[] }>(`/bank/sets${q}`);
}

export function createSet(title: string): Promise<BankSet> {
  return api<BankSet>("/bank/sets", { method: "POST", json: { title } });
}

/** เก็บข้อจากข้อสอบของเอกสาร (หลังบ้านก๊อปข้อตามที่จอแสดง) · โจทย์คล้ายข้อในชุด = duplicate 409 */
export function addFromQuiz(setId: string, src: { docId: string; qid: string }): Promise<unknown> {
  return api(`/bank/sets/${encodeURIComponent(setId)}/questions`, { method: "POST", json: src });
}

// ไม่ขึ้นต้นด้วย "documents" · invalidate ["bank"] = ทุกอย่างของคลังโหลดใหม่
export const bankKeys = {
  all: ["bank"] as const,
  setsFor: (docId: string, qid: string) => ["bank", "sets", "for", docId, qid] as const,
};
