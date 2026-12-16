// สภาพของปุ่มทบทวนในแต่ละแถวของผลวิเคราะห์ (05-plan07 ข้อ 5.4) + ตัวช่วยเรื่องจบข้อ / จบช่วง
// การตัดสินจริงอยู่ที่หลังบ้าน ตรงนี้แค่เลือกว่าจะโชว์อะไร
import type { AnalysisRange } from "@/features/quiz/api";
import type { DocReview, ReviewQuestion, ReviewRange } from "./api";

export type ReviewButton = "start" | "running" | "busy" | "error" | "continue" | "done" | "none";

/**
 * เช็กตามลำดับ: ทำได้ดี → ไม่มีปุ่ม · มีรายการแล้ว → ทบทวนแล้ว / ทบทวนต่อ
 * · มีงานกำลังทำ → ช่วงนี้ = กำลังออก · ช่วงอื่น = รอ · งานของช่วงนี้พัง → ลองใหม่ · ที่เหลือ → ทบทวน
 */
export function reviewButton(r: AnalysisRange, review: DocReview | undefined): ReviewButton {
  if (r.status === "good") return "none";
  const entry = review?.ranges[String(r.chunk)];
  if (entry) return entry.status === "done" ? "done" : "continue";
  const job = review?.job;
  if (job?.status === "running") return job.chunk === r.chunk ? "running" : "busy";
  if (job?.status === "error" && job.chunk === r.chunk) return "error";
  return "start";
}

export function isRightAnswer(q: ReviewQuestion, ans: string | null | undefined): boolean {
  return (ans ?? "").toLowerCase() === q.answer.toLowerCase();
}

/** ข้อนี้จบแล้ว: ตรวจแล้ว และ (ถูก/ผิด ตอบแล้ว 1 ครั้ง · ปรนัย คำตอบล่าสุดถูก) */
export function questionDone(q: ReviewQuestion): boolean {
  if (q.tries.length === 0) return false;
  return q.type !== "mcq" || isRightAnswer(q, q.tries[q.tries.length - 1]);
}

/** ช่วงนี้ทบทวนจบแล้ว (หลังบ้านตั้ง status เอง) */
export function rangeDone(r: ReviewRange): boolean {
  return r.status === "done";
}
