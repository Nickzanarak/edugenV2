// เรื่องสรุป: GET / POST /documents/{docId}/summary (หลังบ้าน app/summary/ doc_router · 03 รอบ ค)
// สรุปครั้งเดียวต่อเอกสาร · POST ตอนสรุปแล้ว = ได้ผลเดิม · POST ตอนกำลังทำ = ได้สถานะเดิม (ไม่เริ่มใหม่)
import { api } from "@/shared/api/client";
import { useJobQuery, useStartJob, type Job, type JobStatus } from "@/shared/api/job";

export type SummarySection = {
  title: string;
  summary: string;
  /** ช่วงหน้า · ข้อความพิมพ์เองเป็นหน้าจำลอง (ไม่โชว์) · AI ไม่ใส่ = null */
  start: number | null;
  end: number | null;
};

export type DataPoint = { label: string; value: string; unit?: string };

export type DocSummary = {
  /** null = ยังไม่เคยกดสรุป */
  job: Job | null;
  overview: string;
  keyPoints: string[];
  sections: SummarySection[];
  dataPoints: DataPoint[];
};

const path = (docId: string) => `/documents/${encodeURIComponent(docId)}/summary`;

export function getSummary(docId: string): Promise<DocSummary> {
  return api<DocSummary>(path(docId));
}

export function startSummary(docId: string): Promise<DocSummary> {
  return api<DocSummary>(path(docId), { method: "POST" });
}

// ไม่ขึ้นต้นด้วย "documents" เพราะ invalidate docKeys.list (["documents"]) จะโดนที่จำของสรุปด้วย
export const summaryKeys = { one: (docId: string) => ["summary", docId] as const };

export function useSummary(docId: string, onFinish?: (status: JobStatus, data: DocSummary) => void) {
  return useJobQuery({ queryKey: summaryKeys.one(docId), queryFn: () => getSummary(docId), onFinish });
}

export function useStartSummary(docId: string, onStarted?: (data: DocSummary) => void) {
  return useStartJob({ queryKey: summaryKeys.one(docId), mutationFn: () => startSummary(docId), onStarted });
}
