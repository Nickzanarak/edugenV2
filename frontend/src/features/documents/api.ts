// เรื่องเอกสาร: สร้าง (อัปโหลด) · รายการ · ปกแฟ้ม · เปลี่ยนชื่อ · ลบ
// หลังบ้าน: app/documents/ (POST/GET /documents · GET/PATCH/DELETE /documents/{docId})
import { useInfiniteQuery, useQuery, type InfiniteData, type QueryClient } from "@tanstack/react-query";
import { api } from "@/shared/api/client";

export type SourceType = "pdf" | "text";
export type SummaryState = "none" | "running" | "done" | "error";

/** รอบ "ทำทั้งชุด" (05-plan07 ข้อ 7.3) */
export type FullRound = { no: number; score: number; total: number };

export type QuizStats = {
  questionCount: number;
  submitCount: number;
  lastScore: number | null;
  lastTotal: number | null;
  lastFull?: FullRound | null;
  prevFull?: FullRound | null;
};

/** 1 แถวในรายการเอกสาร (GET /documents) */
export type DocListItem = {
  docId: string;
  fileName: string;
  sourceType: SourceType;
  status: "draft" | "active";
  pageCount: number;
  topicCount: number;
  summaryState: SummaryState;
  quizStats: QuizStats;
  qaCount: number;
  hasNote: boolean;
  createdAt: string | null;
  updatedAt: string | null;
};

export type DocList = { items: DocListItem[]; nextCursor: string | null };

/** ปกแฟ้ม (GET /documents/{docId}) = แถว + ช่องที่หัวเอกสารใช้เพิ่ม */
export type DocCover = DocListItem & {
  charCount: number;
  visionFailedPages: number[] | null;
  chunking: { method: string | null; chunkCount: number | null; groups: unknown[] };
};

/** ผลของ POST /documents */
export type DocCreated = {
  docId: string;
  sourceType: SourceType;
  fileName: string;
  pageCount: number;
  topicCount: number;
  chunkCount: number;
  method: string;
  visionFailedPages: number[];
};

// ---------------------------------------------------------------- เพดาน (หลังบ้าน รอบ ข)
// หน้าเว็บไม่บอกเพดานล่วงหน้า เตือนเฉพาะตอนเกิน (เจ้าของเลือก)
export const MAX_PDF_BYTES = 50 * 1024 * 1024;
export const MAX_TEXT_CHARS = 750_000;

// ---------------------------------------------------------------- คำขอ

/** อัปโหลด PDF: ฟอร์มฟิลด์ `pdf` · คำขอเดียว รอจนแบ่งเรื่องเสร็จ (4–100 วิ) */
export function createFromPdf(file: File): Promise<DocCreated> {
  const form = new FormData();
  form.append("pdf", file, file.name);
  return api<DocCreated>("/documents", { method: "POST", form });
}

/** ข้อความพิมพ์เอง: ส่ง JSON (ฟอร์มของ FastAPI รับข้อความได้ไม่เกิน 1 MB) · ไม่ใส่ชื่อ = "ข้อความที่พิมพ์" */
export function createFromText(text: string): Promise<DocCreated> {
  return api<DocCreated>("/documents", { method: "POST", json: { text } });
}

export function listDocuments(cursor: string | null): Promise<DocList> {
  const q = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
  return api<DocList>(`/documents${q}`);
}

export function getDocument(docId: string): Promise<DocCover> {
  return api<DocCover>(`/documents/${encodeURIComponent(docId)}`);
}

export function renameDocument(docId: string, fileName: string): Promise<{ docId: string; fileName: string }> {
  return api(`/documents/${encodeURIComponent(docId)}`, { method: "PATCH", json: { fileName } });
}

export function deleteDocument(docId: string): Promise<{ ok: boolean; docId: string }> {
  return api(`/documents/${encodeURIComponent(docId)}`, { method: "DELETE" });
}

// ---------------------------------------------------------------- ที่จำข้อมูล (react-query)

export const docKeys = {
  list: ["documents"] as const,
  one: (docId: string) => ["documents", "one", docId] as const,
};

/** รายการเอกสารทีละ 30 + "ดูเพิ่ม" (หน้าแรกใช้ 3 ชิ้นแรกจากที่เดียวกัน) */
export function useDocumentList(enabled: boolean) {
  return useInfiniteQuery({
    queryKey: docKeys.list,
    queryFn: ({ pageParam }) => listDocuments(pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    enabled,
  });
}

export function useDocument(docId: string) {
  return useQuery({ queryKey: docKeys.one(docId), queryFn: () => getDocument(docId) });
}

/**
 * เครื่องมือเปลี่ยนปก (สรุปเสร็จ · ข้อสอบเพิ่ม/ส่ง · ถาม · บันทึกโน้ต) → แก้ปกที่จำไว้ทันทีด้วยค่าที่รู้แล้ว (ไม่ยิง API)
 * แล้วบอกว่ารายการเอกสารเก่าแล้ว (exact = ไม่โดนปกตัวอื่น · โหลดใหม่ตอนเปิดหน้ารายการ)
 * ไม่ใช้ invalidate ปก เพราะหน้าเครื่องมือเทียบค่ากับปกทุกครั้งที่เปลี่ยน ถ้าหลังบ้านตอบไม่ตรงจะโหลดวนไม่จบ
 */
export function patchCover(qc: QueryClient, docId: string, patch: Partial<DocCover>): void {
  qc.setQueryData<DocCover>(docKeys.one(docId), (d) => (d ? { ...d, ...patch } : d));
  void qc.invalidateQueries({ queryKey: docKeys.list, exact: true });
}

/** แก้แถวในรายการที่จำไว้ (เปลี่ยนชื่อ / ลบ) โดยไม่ต้องโหลดใหม่ */
export function patchListCache(qc: QueryClient, fn: (items: DocListItem[]) => DocListItem[]): void {
  qc.setQueryData<InfiniteData<DocList, string | null>>(docKeys.list, (data) =>
    data ? { ...data, pages: data.pages.map((p) => ({ ...p, items: fn(p.items) })) } : data,
  );
}
