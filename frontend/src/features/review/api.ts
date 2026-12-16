"use client";
// ข้อทบทวนรายช่วง: /documents/{docId}/review (หลังบ้าน app/review/review_service.py · 05-plan07 ข้อ 5)
// - GET = งานออกข้อทบทวน + ทุกช่วงที่มีข้อทบทวน · POST jobs {chunk} = กดทบทวน (งานเบื้องหลัง ถามซ้ำด้วย useJobQuery)
// - เลือกคำตอบก่อนตรวจครั้งแรก = PATCH draft ทันที (แบบ useAnswer ของข้อสอบหลัก) · ตรวจ = check · ตอบปรนัยใหม่ = retry
// - การตัดสินถูกผิดและการจบทำที่หลังบ้าน หน้าเว็บแค่โชว์ตามข้อมูลที่ได้กลับมา
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";
import { api, errorCode } from "@/shared/api/client";
import { useJobQuery, useStartJob, type Job, type JobStatus } from "@/shared/api/job";
import type { QuizType } from "@/features/quiz/api";

export type ReviewQuestion = {
  qid: string;
  type: QuizType;
  question: string;
  /** ปรนัย = ตัวเลือก (สลับแล้ว) · ถูก/ผิด = null */
  choices: string[] | null;
  /** ปรนัย ก–ฉ · ถูก/ผิด "true" / "false" */
  answer: string;
  explain: string;
  /** คำตอบที่เลือกไว้ก่อนกดตรวจครั้งแรก (บันทึกทุกครั้งที่กด) */
  draft: string | null;
  /** คำตอบที่ตรวจแล้ว เรียงตามเวลา · ว่าง = ยังไม่ตรวจ */
  tries: string[];
};

/** ข้อทบทวนของ 1 ช่วง (05-plan07 ข้อ 5.6) */
export type ReviewRange = {
  chunk: number;
  /** "หน้า 12-18" · ข้อความพิมพ์เอง "ส่วนที่ 3" */
  label: string;
  topics: string[];
  moreTopics: boolean;
  requested: number;
  got: number;
  difficulty: string;
  choices: number;
  questions: ReviewQuestion[];
  /** ตั้งตอนกดตรวจครั้งแรก · null = ยังไม่ตรวจ */
  firstTryCorrect: number | null;
  status: "open" | "done";
  createdAt: string | null;
  finishedAt: string | null;
};

/** งานออกข้อทบทวน: สถานะกลาง + ช่วงที่กด + ได้มากี่ข้อ (รู้ตอนจบ) */
export type ReviewJob = Job & { chunk?: number; requested?: number; added?: number };

export type DocReview = { job: ReviewJob | null; ranges: Record<string, ReviewRange> };

/** error ของคำขอเริ่มงานทบทวน (ปุ่มในผลวิเคราะห์ + ปุ่มลองใหม่ในหน้าทบทวน) */
export const REVIEW_START_ERROR: Record<string, string> = {
  network: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ตรวจสอบอินเทอร์เน็ตแล้วกดใหม่",
  server: "เซิร์ฟเวอร์ขัดข้อง กดใหม่อีกครั้ง",
  review_not_allowed: "ช่วงนี้ทบทวนไม่ได้แล้ว (ทบทวนไปแล้ว หรือรอบล่าสุดทำได้ดี) โหลดผลล่าสุดให้แล้ว",
};

// ---------------------------------------------------------------- คำขอ

const path = (docId: string) => `/documents/${encodeURIComponent(docId)}/review`;

export function getReview(docId: string): Promise<DocReview> {
  return api<DocReview>(path(docId));
}

export function startReview(docId: string, chunk: number): Promise<DocReview> {
  return api<DocReview>(`${path(docId)}/jobs`, { method: "POST", json: { chunk } });
}

/** {qid: คำตอบ} · null = ล้างคำตอบ */
export function saveReviewDraft(docId: string, chunk: number, answers: Record<string, string | null>): Promise<{ ok: boolean }> {
  return api<{ ok: boolean }>(`${path(docId)}/${chunk}/draft`, { method: "PATCH", json: answers });
}

export function checkReview(docId: string, chunk: number): Promise<ReviewRange> {
  return api<ReviewRange>(`${path(docId)}/${chunk}/check`, { method: "POST" });
}

export function retryReview(docId: string, chunk: number, qid: string, answer: string): Promise<ReviewRange> {
  return api<ReviewRange>(`${path(docId)}/${chunk}/retry`, { method: "POST", json: { qid, answer } });
}

// ---------------------------------------------------------------- ที่จำ + hook

// ไม่ขึ้นต้นด้วย "documents" (invalidate docKeys.list จะโดนที่จำนี้ด้วย)
export const reviewKeys = { one: (docId: string) => ["review", docId] as const };

/** ใส่รายการของช่วงที่ได้จาก check / retry ลงที่จำ (ไม่ต้องโหลดใหม่ทั้งก้อน) */
export function putRange(qc: QueryClient, docId: string, r: ReviewRange): void {
  qc.setQueryData<DocReview>(reviewKeys.one(docId), (d) => d && { ...d, ranges: { ...d.ranges, [String(r.chunk)]: r } });
}

export function useReview(docId: string, onFinish?: (status: JobStatus, data: DocReview) => void) {
  return useJobQuery({ queryKey: reviewKeys.one(docId), queryFn: () => getReview(docId), onFinish });
}

export function useStartReview(docId: string, onStarted?: (data: DocReview) => void) {
  return useStartJob<DocReview, number>({
    queryKey: reviewKeys.one(docId),
    mutationFn: (chunk) => startReview(docId, chunk),
    onStarted,
  });
}

/**
 * เลือกคำตอบก่อนตรวจครั้งแรก: ขึ้นจอทันที แล้วส่ง PATCH ตามลำดับที่กด (คิวเดียว แบบ useAnswer ของข้อสอบหลัก)
 * ส่งไม่สำเร็จ → คืนคำตอบที่บันทึกได้ล่าสุดของข้อนั้น (ถ้ายังไม่ได้กดใหม่) + บอก error ใต้ตัวเลือก
 * `flush()` รอให้คิวหมดก่อนกดตรวจ
 */
export function useReviewDraft(docId: string, chunk: number) {
  const qc = useQueryClient();
  const key = reviewKeys.one(docId);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const seq = useRef(0);
  const latest = useRef(new Map<string, number>());
  const confirmed = useRef(new Map<string, string | null>());
  const [error, setError] = useState<{ qid: string; code: string } | null>(null);

  const choose = useCallback((qid: string, ans: string) => {
    const data = qc.getQueryData<DocReview>(key);
    const before = data?.ranges[String(chunk)]?.questions.find((q) => q.qid === qid)?.draft ?? null;
    if (!confirmed.current.has(qid)) confirmed.current.set(qid, before);
    const mine = ++seq.current;
    latest.current.set(qid, mine);
    setError(null);
    void qc.cancelQueries({ queryKey: key });
    const put = (value: string | null) =>
      qc.setQueryData<DocReview>(key, (d) => {
        const r = d?.ranges[String(chunk)];
        if (!d || !r) return d;
        const questions = r.questions.map((q) => (q.qid === qid ? { ...q, draft: value } : q));
        return { ...d, ranges: { ...d.ranges, [String(chunk)]: { ...r, questions } } };
      });
    put(ans);
    queue.current = queue.current
      .then(() => saveReviewDraft(docId, chunk, { [qid]: ans }))
      .then(() => { confirmed.current.set(qid, ans); })
      .catch((err: unknown) => {
        const code = errorCode(err);
        setError({ qid, code });
        if (code === "question_locked" || code === "unknown_question" || code === "not_found") {
          void qc.invalidateQueries({ queryKey: key });
        } else if (latest.current.get(qid) === mine) {
          put(confirmed.current.get(qid) ?? null);
        }
      });
    // key เปลี่ยนตาม docId เท่านั้น
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [qc, docId, chunk]);

  const flush = useCallback(() => queue.current, []);

  return { choose, flush, error };
}
