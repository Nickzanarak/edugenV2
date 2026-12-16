// หน้าความก้าวหน้า: GET /progress (หลังบ้าน app/progress/progress_service.py · 05-plan07 ข้อ 6.2)
// หลังบ้านอ่านแค่ปกแฟ้ม คิดตัวเลขและเรียงลำดับมาให้แล้ว หน้าเว็บแค่แสดง
// ที่จำ key ["progress"] · ส่งข้อสอบ / ทบทวนเสร็จ สั่งโหลดใหม่ให้เอง (QuizScreen · ReviewScreen)
import { useQuery } from "@tanstack/react-query";
import { api } from "@/shared/api/client";

/** "up" = % ของรอบทำทั้งชุดล่าสุดสูงกว่ารอบก่อน · null = เท่ากัน / ยังไม่ถึง 2 รอบ */
export type Trend = "up" | "down" | null;

export type ProgressTotals = { books: number; score: number; total: number; pending: number };

export type NeedReview = {
  docId: string;
  fileName: string;
  lastScore: number | null;
  lastTotal: number | null;
  /** ช่วงที่พลาดในการส่งล่าสุด และยังทบทวนไม่เสร็จ */
  pending: number;
  updatedAt: string | null;
};

export type ProgressBook = {
  docId: string;
  fileName: string;
  sourceType: "pdf" | "text";
  lastScore: number | null;
  lastTotal: number | null;
  submitCount: number;
  trend: Trend;
  updatedAt: string | null;
};

export type Progress = { totals: ProgressTotals; needReview: NeedReview[]; books: ProgressBook[] };

export const progressKeys = { all: ["progress"] as const };

export function getProgress(): Promise<Progress> {
  return api<Progress>("/progress");
}

/** staleTime 0: ตัวเลขเปลี่ยนได้จากหลายที่ (ส่งข้อสอบ ทบทวน ลบ/เปลี่ยนชื่อเอกสาร) เปิดหน้าเมื่อไหร่อ่านใหม่ (อ่านแค่ปก เบา) */
export function useProgress() {
  return useQuery({ queryKey: progressKeys.all, queryFn: getProgress, staleTime: 0 });
}

/** % ปัดเศษ · ไม่มีข้อ = null */
export function percent(score: number | null, total: number | null): number | null {
  return score != null && total ? Math.round((score / total) * 100) : null;
}
