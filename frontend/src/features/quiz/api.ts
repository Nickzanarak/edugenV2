// เรื่องข้อสอบของเอกสาร: /documents/{docId}/quiz (หลังบ้าน app/quiz/doc_quiz.py · 03 รอบ ง)
// - GET = ข้อสอบ + ผลส่งทุกครั้ง + สถานะงานออกข้อ · POST jobs = กดสร้าง (งานเบื้องหลัง ถามซ้ำด้วย useJobQuery)
// - ตัวเลือกสลับมาแล้วจากหลังบ้าน หน้าเว็บห้ามสลับซ้ำ · เลือกคำตอบ = PATCH answers ทันที · ส่ง = submit · ทำใหม่ = retake
// - เพดาน 15 ข้อต่อชนิด (นับรวมทุกครั้งที่กด) + 30 ข้อต่อเอกสาร · ขอเกิน = quota_full 409 ไม่เริ่มงาน
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";
import { api, errorCode } from "@/shared/api/client";
import { useJobQuery, useStartJob, type Job, type JobStatus } from "@/shared/api/job";

export type QuizType = "mcq" | "tf";
export type QuizMode = "source" | "applied";
export type Difficulty = "easy" | "medium" | "hard";

export type QuizQuestion = {
  qid: string;
  type: QuizType;
  question: string;
  /** ปรนัย = ตัวเลือก (สลับแล้ว) · ถูก/ผิด = null */
  choices: string[] | null;
  /** ปรนัย ก–ฉ · ถูก/ผิด "true" / "false" */
  answer: string;
  explain: string;
  userAnswer: string | null;
  /** ล็อกในการส่งครั้งที่เท่าไร · null = ยังแก้ได้ (อยู่ในรอบที่กำลังทำ) */
  lockedAt: number | null;
  difficulty: Difficulty;
  mode: QuizMode;
};

export type QuizSubmit = {
  no: number;
  at: string;
  score: number;
  total: number;
  /** "full" ทำทั้งชุด · "add" ส่งเฉพาะข้อที่ขอเพิ่ม · การส่งก่อนมีฟีเจอร์นี้ = null */
  kind?: "full" | "add" | null;
  /** จำนวนข้อที่ส่งในรอบนั้น */
  added?: number | null;
  answers: Record<string, string | null>;
};

/** 1 ช่วง (= ก้อนเนื้อหา) ในผลวิเคราะห์จุดอ่อน (05-plan07 ข้อ 4) */
export type AnalysisRange = {
  chunk: number;
  /** "หน้า 12-18" · ข้อความพิมพ์เอง "ส่วนที่ 3" */
  label: string;
  /** หัวข้อคำใบ้ 3 ตัวแรก */
  topics: string[];
  moreTopics: boolean;
  total: number;
  wrong: number;
  status: "weak" | "good";
};

/** ผลวิเคราะห์ของการส่งล่าสุด · ranges เรียงแล้ว (พลาด ผิดมากก่อน → ทำได้ดี) */
export type Analysis = { round: number; ranges: AnalysisRange[]; weakCount: number };

/** งานออกข้อ: สถานะกลาง + การตั้งค่าที่กด + ได้มากี่ข้อ (รู้ตอนจบ) */
export type QuizJob = Job & {
  requested?: number;
  added?: number;
  type?: QuizType;
  mode?: QuizMode;
  difficulty?: Difficulty;
  choices?: number;
};

export type DocQuiz = {
  job: QuizJob | null;
  questions: QuizQuestion[];
  submits: QuizSubmit[];
  /** ยังไม่เคยส่ง = null */
  analysis: Analysis | null;
};

export type QuizSettings = { type: QuizType; mode: QuizMode; difficulty: Difficulty; choices: number; count: number };

export const PER_TYPE_MAX = 15;
export const DOC_MAX = 30;
export const LETTERS = ["ก", "ข", "ค", "ง", "จ", "ฉ"];

export const TYPE_TH: Record<QuizType, string> = { mcq: "ปรนัย", tf: "ถูก/ผิด" };
export const MODE_TH: Record<QuizMode, string> = { source: "ถามจากเนื้อหา", applied: "ประยุกต์" };
export const DIFF_TH: Record<Difficulty, string> = { easy: "ง่าย", medium: "ปานกลาง", hard: "ยาก" };

// เหตุที่ออกข้อไม่สำเร็จ ตาม job.errorCode (02 §5.7) · ใช้ทั้งข้อสอบหลักและข้อทบทวน · ไม่มีในตาราง = "เกิดข้อผิดพลาด"
export const JOB_REASON: Record<string, string> = {
  ai_failed: "เชื่อมต่อ AI ไม่สำเร็จ",
  no_new_questions: "ออกข้อใหม่ที่ไม่ซ้ำของเดิมไม่ได้",
  job_timeout: "ทำนานเกิน 10 นาที",
  save_failed: "บันทึกข้อสอบไม่สำเร็จ",
  document_corrupt: "อ่านเนื้อหาเอกสารไม่ได้",
  not_found: "ไม่พบเอกสารนี้แล้ว",
};

export const DEFAULT_SETTINGS: QuizSettings = { type: "mcq", mode: "source", difficulty: "medium", choices: 4, count: 5 };

/** ยังสร้างชนิดนี้ได้อีกกี่ข้อ (สูตรเดียวกับหลังบ้าน room_left) */
export function roomLeft(questions: QuizQuestion[], type: QuizType): number {
  const used = questions.filter((q) => q.type === type).length;
  return Math.max(0, Math.min(PER_TYPE_MAX - used, DOC_MAX - questions.length));
}

/** การตั้งค่าของงานล่าสุด (ไว้กด "ลองใหม่" ด้วยค่าเดิม / เปิดฟอร์มด้วยค่าเดิม) */
export function settingsOf(job: QuizJob | null): QuizSettings {
  if (!job) return DEFAULT_SETTINGS;
  return {
    type: job.type ?? DEFAULT_SETTINGS.type,
    mode: job.mode ?? DEFAULT_SETTINGS.mode,
    difficulty: job.difficulty ?? DEFAULT_SETTINGS.difficulty,
    choices: job.choices ?? DEFAULT_SETTINGS.choices,
    count: job.requested ?? DEFAULT_SETTINGS.count,
  };
}

/** ข้อความคำตอบให้คนอ่าน: ปรนัย "ข  ห้องล่างซ้าย" · ถูก/ผิด "จริง" / "เท็จ" */
export function answerText(q: QuizQuestion, ans: string | null): { letter: string | null; text: string } {
  if (!ans) return { letter: null, text: "ไม่ได้ตอบ" };
  if (q.type === "tf") return { letter: null, text: ans.toLowerCase() === "true" ? "จริง" : "เท็จ" };
  const i = LETTERS.indexOf(ans);
  return { letter: ans, text: q.choices?.[i] ?? "" };
}

export function isRight(q: QuizQuestion): boolean {
  return (q.userAnswer ?? "").toLowerCase() === q.answer.toLowerCase();
}

// ---------------------------------------------------------------- คำขอ

const path = (docId: string) => `/documents/${encodeURIComponent(docId)}/quiz`;

export function getQuiz(docId: string): Promise<DocQuiz> {
  return api<DocQuiz>(path(docId));
}

export function startQuiz(docId: string, s: QuizSettings): Promise<DocQuiz> {
  return api<DocQuiz>(`${path(docId)}/jobs`, { method: "POST", json: s });
}

/** {qid: คำตอบ} · null = ล้างคำตอบ */
export function saveAnswers(docId: string, answers: Record<string, string | null>): Promise<{ ok: boolean }> {
  return api<{ ok: boolean }>(`${path(docId)}/answers`, { method: "PATCH", json: answers });
}

export type SubmitResult = { no: number; score: number; total: number };

export function submitQuiz(docId: string): Promise<SubmitResult> {
  return api<SubmitResult>(`${path(docId)}/submit`, { method: "POST" });
}

export function retakeQuiz(docId: string): Promise<DocQuiz> {
  return api<DocQuiz>(`${path(docId)}/retake`, { method: "POST" });
}

// ---------------------------------------------------------------- ที่จำ + hook

// ไม่ขึ้นต้นด้วย "documents" (invalidate docKeys.list จะโดนที่จำของข้อสอบด้วย)
export const quizKeys = { one: (docId: string) => ["quiz", docId] as const };

export function useQuiz(docId: string, onFinish?: (status: JobStatus, data: DocQuiz) => void) {
  return useJobQuery({ queryKey: quizKeys.one(docId), queryFn: () => getQuiz(docId), onFinish });
}

export function useStartQuiz(docId: string, onStarted?: (data: DocQuiz) => void) {
  return useStartJob<DocQuiz, QuizSettings>({
    queryKey: quizKeys.one(docId),
    mutationFn: (s) => startQuiz(docId, s),
    onStarted,
  });
}

/**
 * เลือกคำตอบ: ขึ้นจอทันที แล้วส่ง PATCH ตามลำดับที่กด (คิวเดียว กันคำขอเก่ามาถึงทีหลังทับคำขอใหม่)
 * ส่งไม่สำเร็จ → คืนคำตอบที่บันทึกได้ล่าสุดของข้อนั้น (ถ้ายังไม่ได้กดใหม่) + บอก error ใต้ตัวเลือก
 * `flush()` รอให้คิวหมดก่อนกดส่ง
 */
export function useAnswer(docId: string) {
  const qc = useQueryClient();
  const key = quizKeys.one(docId);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const seq = useRef(0);
  const latest = useRef(new Map<string, number>());
  const confirmed = useRef(new Map<string, string | null>());
  const [error, setError] = useState<{ qid: string; code: string } | null>(null);

  const choose = useCallback((qid: string, ans: string) => {
    const data = qc.getQueryData<DocQuiz>(key);
    const before = data?.questions.find((q) => q.qid === qid)?.userAnswer ?? null;
    if (!confirmed.current.has(qid)) confirmed.current.set(qid, before);
    const mine = ++seq.current;
    latest.current.set(qid, mine);
    setError(null);
    void qc.cancelQueries({ queryKey: key });
    const put = (value: string | null) =>
      qc.setQueryData<DocQuiz>(key, (d) => d && {
        ...d, questions: d.questions.map((q) => (q.qid === qid ? { ...q, userAnswer: value } : q)),
      });
    put(ans);
    queue.current = queue.current
      .then(() => saveAnswers(docId, { [qid]: ans }))
      .then(() => { confirmed.current.set(qid, ans); })
      .catch((err: unknown) => {
        const code = errorCode(err);
        setError({ qid, code });
        if (code === "question_locked" || code === "unknown_question") {
          void qc.invalidateQueries({ queryKey: key });
        } else if (latest.current.get(qid) === mine) {
          put(confirmed.current.get(qid) ?? null);
        }
      });
    // key เปลี่ยนตาม docId เท่านั้น
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [qc, docId]);

  const flush = useCallback(() => queue.current, []);

  return { choose, flush, error };
}
