"use client";
// หน้าทบทวน 1 ช่วง (05-plan07 ข้อ 5.2 / 5.5) · เปิดแทนเนื้อในแท็บข้อสอบ ปุ่ม "กลับไปผลวิเคราะห์" กลับที่เดิม
// สภาพ: กำลังโหลด · โหลดไม่สำเร็จ · กำลังออกข้อ (ขั้น ออกปรนัย → ออกถูก/ผิด) · ออกไม่สำเร็จ (ลองใหม่ได้ สิทธิ์ยังอยู่)
//       · ก่อนตรวจ (เลือกคำตอบ บันทึกทันที) · หลังตรวจ (ปรนัยที่ผิด ขีดฆ่าตัวที่เลือกแล้วเลือกใหม่ · ถูก/ผิดที่ผิด เฉลยทันที)
//       · จบแล้ว (ครั้งแรกถูกกี่ข้อ + คำอธิบายทุกข้อ) · เปิดจาก "ทบทวนแล้ว" = หน้าเดียวกันแบบอ่านอย่างเดียว
// คำอธิบายของข้อที่ยังไม่จบรอโชว์ตอนจบ (กันกดไล่ตัวเลือกโดยไม่อ่าน) ยกเว้นถูก/ผิดที่ตอบผิด
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { errorCode } from "@/shared/api/client";
import { errorText } from "@/shared/api/errors";
import { Button } from "@/shared/ui/Button";
import { Icon } from "@/shared/ui/Icon";
import { FieldError } from "@/shared/ui/Notice";
import { Skeleton } from "@/shared/ui/Skeleton";
import { EmptyState, ErrorState, RunningState, type StepItem } from "@/shared/ui/StatusBox";
import { TOPICS_SHOWN } from "@/features/quiz/AnalysisBox";
import { JOB_REASON, LETTERS, quizKeys } from "@/features/quiz/api";
import { VerdictTag } from "@/features/quiz/parts";
import {
  checkReview, putRange, retryReview, REVIEW_START_ERROR, reviewKeys, useReview, useReviewDraft, useStartReview,
  type ReviewJob, type ReviewQuestion, type ReviewRange,
} from "./api";
import { isRightAnswer, questionDone } from "./state";

const SERVER = { network: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ตรวจสอบอินเทอร์เน็ตแล้วกดใหม่", server: "เซิร์ฟเวอร์ขัดข้อง กดใหม่อีกครั้ง" };

// เหตุที่บันทึกคำตอบไม่ได้ (ต่อท้าย "ยังไม่ได้บันทึกคำตอบข้อนี้")
const DRAFT_ERROR: Record<string, string> = {
  network: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้",
  server: "เซิร์ฟเวอร์ขัดข้อง",
  question_locked: "ข้อนี้ตรวจแล้ว",
  unknown_question: "ไม่พบข้อนี้แล้ว",
  bad_answer: "คำตอบไม่ถูกต้อง",
};

const CHECK_ERROR: Record<string, string> = {
  ...SERVER,
  incomplete: "ยังมีข้อที่คำตอบยังไม่ถูกบันทึก ลองเลือกคำตอบข้อนั้นใหม่แล้วกดตรวจอีกครั้ง",
  already_checked: "ตรวจไปแล้ว โหลดผลล่าสุดให้แล้ว",
};

const RETRY_ERROR: Record<string, string> = {
  ...SERVER,
  retry_not_allowed: "ข้อนี้ตอบใหม่ไม่ได้แล้ว โหลดผลล่าสุดให้แล้ว",
  bad_answer: "คำตอบไม่ถูกต้อง",
};

const STEPS = [
  { key: "mcq", label: "ออกปรนัย 2 ข้อ" },
  { key: "tf", label: "ออกถูก/ผิด 2 ข้อ" },
];

export function ReviewScreen({ docId, chunk, onBack }: { docId: string; chunk: number; onBack: () => void }) {
  const qc = useQueryClient();
  const review = useReview(docId);
  const start = useStartReview(docId);
  const draft = useReviewDraft(docId, chunk);

  const reload = () => void qc.invalidateQueries({ queryKey: reviewKeys.one(docId) });
  const got = (r: ReviewRange) => {
    putRange(qc, docId, r);
    if (r.status === "done") void qc.invalidateQueries({ queryKey: ["progress"] });
  };

  const check = useMutation({
    mutationFn: async () => {
      await draft.flush();
      return checkReview(docId, chunk);
    },
    onSuccess: got,
    onError: (err) => {
      if (["incomplete", "already_checked", "not_found"].includes(errorCode(err))) reload();
    },
  });

  const retry = useMutation({
    mutationFn: (v: { qid: string; answer: string }) => retryReview(docId, chunk, v.qid, v.answer),
    onSuccess: got,
    onError: (err) => {
      if (["retry_not_allowed", "not_found"].includes(errorCode(err))) reload();
    },
  });

  const onStart = () => start.mutate(chunk, {
    onError: (err) => {
      if (errorCode(err) === "review_not_allowed") {
        reload();
        void qc.invalidateQueries({ queryKey: quizKeys.one(docId) });
      }
    },
  });

  const back = <Button onClick={onBack}><Icon name="back" />กลับไปผลวิเคราะห์</Button>;

  if (review.isPending) {
    return (
      <div className="grid gap-4" aria-busy="true" aria-label="กำลังโหลดข้อทบทวน">
        <Skeleton height={34} width="40%" />
        <Skeleton height={14} width="30%" />
        <Skeleton height={120} className="mt-4" />
        <Skeleton height={120} />
      </div>
    );
  }

  if (review.isError && !review.data) {
    return (
      <ErrorState tag="โหลดข้อทบทวนไม่สำเร็จ" title="เปิดข้อทบทวนตอนนี้ไม่ได้"
        actions={<><Button tone="pink" onClick={() => void review.refetch()}><Icon name="retry" />ลองใหม่</Button>{back}</>}>
        <p>ข้อทบทวนและคำตอบของคุณยังอยู่ครบ แค่ดึงมาไม่สำเร็จ {errorText(review.error, SERVER)}</p>
      </ErrorState>
    );
  }

  const data = review.data;
  const entry = data.ranges[String(chunk)];
  const job = data.job;

  if (!entry) {
    if (job?.status === "running" && job.chunk === chunk) {
      return (
        <div className="grid gap-5">
          <div>{back}</div>
          <RunningState label="กำลังออกข้อทบทวน" startedAt={job.startedAt} title="ข้อทบทวน 4 ข้อ (ปรนัย 2 · ถูก/ผิด 2)"
            steps={runSteps(job)} color="pink">
            {review.isError && <p className="text-ink2">เช็กสถานะไม่สำเร็จชั่วคราว ระบบจะลองใหม่เอง</p>}
            <p className="text-ink2">กรุณารอสักครู่ ออกเฉพาะจากช่วงนี้ ระดับปานกลาง</p>
          </RunningState>
        </div>
      );
    }
    if (job?.status === "error" && job.chunk === chunk) {
      return (
        <ErrorState tag="ออกข้อทบทวนไม่สำเร็จ" title={JOB_REASON[job.errorCode ?? ""] ?? "เกิดข้อผิดพลาด"}
          actions={
            <>
              <Button tone="pink" disabled={start.isPending} onClick={onStart}>
                <Icon name="retry" />{start.isPending ? "กำลังเริ่มใหม่…" : "ลองใหม่"}
              </Button>
              {back}
            </>
          }>
          <p>ยังไม่นับว่าใช้สิทธิ์ทบทวนช่วงนี้ กดลองใหม่ได้เลย</p>
          {start.isError && <FieldError>{errorText(start.error, REVIEW_START_ERROR)}</FieldError>}
        </ErrorState>
      );
    }
    const busy = job?.status === "running";
    return (
      <EmptyState tint="pink" icon={busy ? "clock" : "quiz"}
        title={busy ? "รอข้อทบทวนช่วงอื่นเสร็จก่อน" : "ยังไม่มีข้อทบทวนของช่วงนี้"} action={back}>
        <p>{busy ? "ออกข้อทบทวนได้ทีละช่วงต่อเอกสาร เสร็จแล้วกลับมากดทบทวนช่วงนี้ได้" : "กดปุ่ม \"ทบทวน\" ที่แถวของช่วงนี้ในผลวิเคราะห์"}</p>
      </EmptyState>
    );
  }

  return (
    <RangeView
      entry={entry}
      back={back}
      busy={check.isPending || retry.isPending}
      onChoose={draft.choose}
      onRetry={(qid, answer) => retry.mutate({ qid, answer })}
      errorOf={(qid) => {
        if (draft.error?.qid === qid) return `ยังไม่ได้บันทึกคำตอบข้อนี้ (${errorText(draft.error.code, DRAFT_ERROR)}) ลองเลือกอีกครั้ง`;
        if (retry.isError && retry.variables?.qid === qid) return errorText(retry.error, RETRY_ERROR);
        return null;
      }}
      checking={check.isPending}
      checkError={check.isError ? errorText(check.error, CHECK_ERROR) : null}
      onCheck={() => check.mutate()}
    />
  );
}

// ---------------------------------------------------------------- รายการของช่วง

function RangeView({ entry, back, busy, onChoose, onRetry, errorOf, checking, checkError, onCheck }: {
  entry: ReviewRange;
  back: ReactNode;
  /** กำลังตรวจ / กำลังส่งคำตอบใหม่ = กดตัวเลือกไม่ได้ชั่วคราว */
  busy: boolean;
  onChoose: (qid: string, ans: string) => void;
  onRetry: (qid: string, ans: string) => void;
  errorOf: (qid: string) => string | null;
  checking: boolean;
  checkError: string | null;
  onCheck: () => void;
}) {
  const qs = entry.questions;
  const n = qs.length;
  const checked = entry.firstTryCorrect !== null;
  const finished = entry.status === "done";
  const answered = qs.filter((q) => q.draft).length;
  const left = qs.filter((q) => !questionDone(q)).length;
  const topics = entry.topics.slice(0, TOPICS_SHOWN);
  const more = entry.moreTopics || entry.topics.length > TOPICS_SHOWN;
  const mcq = qs.filter((q) => q.type === "mcq").length;
  const summary = `ทบทวนเสร็จแล้ว · ครั้งแรกถูก ${entry.firstTryCorrect ?? 0} จาก ${n} ข้อ`;

  return (
    <div className="grid gap-5">
      <div>{back}</div>

      <header className="grid gap-1">
        <h2 className="text-[1.5rem] [overflow-wrap:anywhere]">
          ทบทวน {entry.label}
          {topics.length > 0 && (
            <span className="font-body font-normal text-ink2 text-lg"> · {topics.join(", ")}{more ? ", …" : ""}</span>
          )}
        </h2>
        <p className="text-ink2">
          {entry.got < entry.requested
            ? `ได้ ${entry.got} จาก ${entry.requested} ข้อ เนื้อหาช่วงนี้สั้น`
            : `ได้ ${n} ข้อ (ปรนัย ${mcq} · ถูก/ผิด ${n - mcq})`}
        </p>
      </header>

      {finished ? (
        <section role="status"
          className="grid gap-1.5 px-7 py-5 rounded-4xl bg-mint-tint border-[2.5px] border-mint-dk shadow-edge-5 shadow-mint-dk max-md:px-5">
          <p className="inline-flex items-center gap-2 font-head font-semibold text-xl">
            <Icon name="check" size={26} stroke={3} />{summary}
          </p>
          <p>อยากรู้ว่าดีขึ้นไหม กด &quot;ทำข้อสอบใหม่&quot; แล้วดูผลวิเคราะห์อีกครั้ง</p>
        </section>
      ) : (
        <p className="font-medium">
          {checked
            ? "ข้อปรนัยที่ผิด ตัวเลือกที่เลือกไปแล้วถูกขีดฆ่า เลือกใหม่จนถูก แล้วคำอธิบายทุกข้อจะขึ้นตอนจบ"
            : "ตอบให้ครบทุกข้อ แล้วกด \"ตรวจคำตอบ\""}
        </p>
      )}

      <ol className="border-t-2 border-soft">
        {qs.map((q, i) => (
          <ReviewItem key={q.qid} q={q} no={i + 1} checked={checked} finished={finished} busy={busy}
            error={errorOf(q.qid)}
            onPick={(ans) => (checked ? onRetry(q.qid, ans) : onChoose(q.qid, ans))} />
        ))}
      </ol>

      {!checked && (
        <div className="grid gap-2">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="font-medium text-ink2" aria-live="polite">
              {answered === n ? "ตอบครบแล้ว กดตรวจได้เลย" : `ตอบแล้ว ${answered} จาก ${n} ข้อ`}
            </span>
            <Button tone="pink" size="lg" disabled={answered < n || checking} onClick={onCheck}>
              {checking ? "กำลังตรวจ…" : answered === n ? "ตรวจคำตอบ" : `ยังไม่ได้ตอบ ${n - answered} ข้อ`}
            </Button>
          </div>
          {checkError && <FieldError>{checkError}</FieldError>}
        </div>
      )}
      {checked && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="font-medium" aria-live="polite">
            {finished ? summary : `เหลือข้อปรนัยที่ยังไม่ถูก ${left} ข้อ`}
          </span>
          {finished && back}
        </div>
      )}
    </div>
  );
}

function ReviewItem({ q, no, checked, finished, busy, error, onPick }: {
  q: ReviewQuestion; no: number; checked: boolean; finished: boolean; busy: boolean;
  error: string | null; onPick: (ans: string) => void;
}) {
  const solved = questionDone(q);
  const firstRight = checked && isRightAnswer(q, q.tries[0]);
  const tfWrong = q.type === "tf" && checked && !firstRight;
  const mcqWrong = q.type === "mcq" && checked && !solved;
  const ok = q.type === "mcq" ? solved : firstRight;
  const word = !ok ? "ผิด" : q.type === "mcq" && q.tries.length > 1 ? `ถูก (ครั้งที่ ${q.tries.length})` : "ถูก";

  return (
    <li className="grid gap-3 py-5 px-1 border-b-2 border-soft">
      <div className="grid grid-cols-[40px_1fr_auto] gap-3 items-start">
        <span className="size-9.5 grid place-items-center rounded-full border-2 border-line font-head font-medium">{no}</span>
        <p id={`rq-${q.qid}`} className="font-head font-medium text-[1.15rem] whitespace-pre-line [overflow-wrap:anywhere]">
          {q.question}
        </p>
        {checked && <VerdictTag ok={ok} word={word} />}
      </div>
      <div className="grid gap-2.5 pl-13 max-md:pl-0">
        <Choices q={q} checked={checked} busy={busy} onPick={onPick} />
        {mcqWrong && <p className="font-medium text-bad">ผิด — ตัดตัวเลือกที่เลือกผิดออกแล้ว ลองเลือกใหม่</p>}
        {tfWrong && <p className="font-medium">คำตอบที่ถูกคือ <b className="font-semibold">{tfText(q.answer)}</b></p>}
        {(finished || tfWrong) && q.explain && (
          <p className="px-3.5 py-2.5 rounded-lg bg-wash whitespace-pre-line [overflow-wrap:anywhere]">
            <b className="font-head font-medium">เฉลย</b> {q.explain}
          </p>
        )}
        {error && <FieldError>{error}</FieldError>}
      </div>
    </li>
  );
}

// ---------------------------------------------------------------- ตัวเลือก

/** idle = กดได้ · picked = เลือกไว้ (ก่อนตรวจ) · struck = เลือกแล้วผิด (ขีดฆ่า) · right = คำตอบที่ถูก · off = ปิด */
type Opt = "idle" | "picked" | "struck" | "right" | "off";

const OPT: Record<Opt, string> = {
  idle: "bg-white border-line shadow-edge-4 shadow-line cursor-pointer hover:bg-wash active:translate-y-0.75 active:shadow-edge-1",
  picked: "bg-pink-tint border-pink-dk shadow-edge-4 shadow-pink-dk cursor-pointer",
  struck: "bg-bad-tint border-bad text-ink2 cursor-not-allowed",
  right: "bg-good-tint border-good cursor-default",
  off: "bg-white border-line text-ink2 cursor-default",
};

const DOT: Record<Opt, string> = {
  idle: "border-line bg-white",
  picked: "border-pink-dk bg-pink",
  struck: "border-bad bg-white text-bad",
  right: "border-good bg-white text-good",
  off: "border-line bg-white",
};

const SR: Partial<Record<Opt, string>> = { struck: " (เลือกแล้ว ผิด)", right: " (คำตอบที่ถูก)", picked: " (เลือกไว้)" };

function optState(q: ReviewQuestion, value: string, checked: boolean): Opt {
  const v = value.toLowerCase();
  if (!checked) return (q.draft ?? "").toLowerCase() === v ? "picked" : "idle";
  const tried = q.tries.some((t) => t.toLowerCase() === v);
  const isAnswer = q.answer.toLowerCase() === v;
  // ปรนัยที่ยังไม่ถูก: ห้ามเปิดเผยเฉลย · ถูก/ผิด: ตรวจแล้วเฉลยเลยเสมอ
  const reveal = q.type === "tf" || questionDone(q);
  if (isAnswer && reveal) return "right";
  if (tried) return "struck";
  return reveal ? "off" : "idle";
}

function Choices({ q, checked, busy, onPick }: { q: ReviewQuestion; checked: boolean; busy: boolean; onPick: (ans: string) => void }) {
  const options = q.type === "tf"
    ? [{ value: "true", letter: null, text: "จริง" }, { value: "false", letter: null, text: "เท็จ" }]
    : (q.choices ?? []).map((text, j) => ({ value: LETTERS[j], letter: LETTERS[j], text }));

  return (
    <div className={q.type === "tf" ? "grid grid-cols-2 gap-3" : "grid gap-2.5"} role="group" aria-labelledby={`rq-${q.qid}`}>
      {options.map((o) => {
        const s = optState(q, o.value, checked);
        const clickable = (s === "idle" || s === "picked") && !busy;
        return (
          <button
            key={o.value} type="button"
            aria-pressed={!checked ? s === "picked" : undefined}
            disabled={!clickable}
            onClick={() => onPick(o.value)}
            className={
              "grid items-center gap-3 min-h-14 py-2 rounded-2xl border-2 font-medium text-left mb-1 " +
              "transition-[translate,box-shadow,background-color] duration-[80ms] disabled:cursor-default " +
              (o.letter ? "grid-cols-[44px_1fr_auto] pl-2 pr-4 " : "grid-cols-[1fr_auto] px-4 font-head text-lg ") +
              OPT[s] + (busy && (s === "idle" || s === "picked") ? " opacity-70" : "")
            }
          >
            {o.letter && (
              <span className={`size-10 grid place-items-center rounded-full border-2 font-head font-medium ${DOT[s]}`}>{o.letter}</span>
            )}
            <span className={`[overflow-wrap:anywhere]${s === "struck" ? " line-through decoration-2 decoration-bad" : ""}`}>
              {o.text}<span className="sr-only">{SR[s] ?? ""}</span>
            </span>
            {s === "struck" && <Icon name="x" size={22} stroke={3} className="text-bad" />}
            {s === "right" && <Icon name="check" size={22} stroke={3} className="text-good" />}
          </button>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------- ตัวช่วย

function tfText(v: string): string {
  return v.toLowerCase() === "true" ? "จริง" : "เท็จ";
}

/** ขั้นตาม job.step: mcq → tf · ยังไม่มี step = เพิ่งเริ่ม ถือว่าอยู่ขั้นแรก */
function runSteps(job: ReviewJob): StepItem[] {
  const at = Math.max(0, STEPS.findIndex((s) => s.key === (job.step ?? "mcq")));
  return STEPS.map((s, i) => ({ ...s, state: i < at ? "done" : i === at ? "now" : "wait" }));
}
