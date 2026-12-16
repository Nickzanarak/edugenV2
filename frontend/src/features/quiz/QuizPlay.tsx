"use client";
// ทำข้อสอบทีละข้อ (02 §5.7): "ข้อ 1 จาก 4" · จุดเลขข้อกดข้ามได้ · แถบชมพู (ตอบแล้วกี่ข้อ)
// ตัวเลือกปุ่มใหญ่ กดแล้ววงรอบตัวอักษร (ถูก-ผิดใช้ "จริง / เท็จ") · ข้อสุดท้ายมีปุ่ม "ส่งคำตอบ" (กดได้เมื่อตอบครบ)
// แสดงเฉพาะข้อที่ยังไม่ส่ง · ข้อที่ส่งแล้วดูได้จาก "ดูข้อที่ทำแล้ว"
import { useEffect, useRef, useState, type ReactNode } from "react";
import { errorText } from "@/shared/api/errors";
import { whenShort } from "@/shared/format";
import { Button } from "@/shared/ui/Button";
import { Chip } from "@/shared/ui/Chip";
import { Icon } from "@/shared/ui/Icon";
import { FieldError } from "@/shared/ui/Notice";
import { LETTERS, PER_TYPE_MAX, type QuizQuestion, type QuizSubmit } from "./api";
import { QuestionChips, SaveButton } from "./parts";

// เหตุที่บันทึกคำตอบไม่ได้ (ต่อท้าย "ยังไม่ได้บันทึกคำตอบข้อนี้")
const ANSWER_ERROR: Record<string, string> = {
  network: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้",
  question_locked: "ข้อนี้ส่งไปแล้ว",
  unknown_question: "ไม่พบข้อนี้แล้ว",
  bad_answer: "คำตอบไม่ถูกต้อง",
  server: "เซิร์ฟเวอร์ขัดข้อง",
};

export function QuizPlay({
  questions, all, submits, sub, saved, answerError, onChoose, onSave,
  submitting, submitError, onSubmit, canAdd, onAdd, onShowDone, onShowAnalysis,
}: {
  /** ข้อในรอบนี้ (ยังไม่ส่ง) */
  questions: QuizQuestion[];
  /** ทุกข้อของเอกสาร (นับ "ปรนัย 6/15") */
  all: QuizQuestion[];
  submits: QuizSubmit[];
  /** บรรทัดเล็กใต้ "ข้อ 1 จาก 4" เช่น "ชุดใหม่ ขอ 5 ข้อ ได้มา 4 ข้อ" */
  sub: string | null;
  saved: Set<string>;
  answerError: { qid: string; code: string } | null;
  onChoose: (qid: string, ans: string) => void;
  onSave: (q: QuizQuestion) => void;
  submitting: boolean;
  submitError: ReactNode;
  onSubmit: () => void;
  canAdd: boolean;
  onAdd: () => void;
  onShowDone: () => void;
  /** มีผลวิเคราะห์ของการส่งครั้งล่าสุด = โชว์ปุ่ม "ดูผลวิเคราะห์ครั้งล่าสุด" */
  onShowAnalysis?: () => void;
}) {
  const n = questions.length;
  // เปิดมาที่ข้อแรกที่ยังไม่ได้ตอบ · ตอบครบแล้วเปิดที่ข้อสุดท้าย (ปุ่มส่งอยู่ตรงนั้น)
  const [cur, setCur] = useState(() => {
    const i = questions.findIndex((q) => !q.userAnswer);
    return i === -1 ? questions.length - 1 : i;
  });
  const at = Math.min(cur, n - 1);
  const q = questions[at];
  const answered = questions.filter((x) => x.userAnswer).length;
  const last = at === n - 1;
  const done = answered === n;
  const top = useRef<HTMLElement>(null);

  // เปลี่ยนข้อแล้วหัวข้อหลุดจอ (กด "ข้อถัดไป" ที่อยู่ล่าง) → เลื่อนกลับมาให้เห็นโจทย์
  useEffect(() => {
    const el = top.current;
    if (el && el.getBoundingClientRect().top < 0) el.scrollIntoView({ block: "start" });
  }, [at]);

  const lockedCount = all.length - n;
  const count = (t: "mcq" | "tf") => all.filter((x) => x.type === t).length;

  return (
    <div className="grid gap-4.5">
      {/* หัวข้อ + ป้ายของข้อนี้อยู่แถวเดียวกัน เพื่อให้จอ 1280×720 เห็นโจทย์และตัวเลือกแรกโดยไม่ต้องเลื่อน (02 §4.6) */}
      <section ref={top} className="grid gap-3 scroll-mt-4" aria-label="ความคืบหน้า">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <h2 className="text-[1.35rem] mr-1">ข้อ {at + 1} จาก {n}</h2>
          <QuestionChips q={q} />
          <span className="ml-auto"><SaveButton saved={saved.has(q.qid)} onClick={() => onSave(q)} /></span>
        </div>
        {sub && <p className="-mt-2 text-sm text-ink2">{sub}</p>}
        <nav className="flex flex-wrap gap-1.5" aria-label="ไปที่ข้อ">
          {questions.map((x, i) => (
            <button
              key={x.qid} type="button" onClick={() => setCur(i)}
              aria-current={i === at ? "step" : undefined}
              aria-label={`ข้อ ${i + 1}${x.userAnswer ? " ตอบแล้ว" : ""}`}
              className={
                "size-10 rounded-full border-2 grid place-items-center font-head font-medium cursor-pointer " +
                "aria-[current=step]:outline-3 aria-[current=step]:outline-ink aria-[current=step]:outline-offset-2 " +
                (x.userAnswer ? "bg-pink border-pink-dk" : "bg-white border-line")
              }
            >
              {i + 1}
            </button>
          ))}
        </nav>
        <div className="relative h-3.5 rounded-full border-2 border-ink bg-white overflow-hidden" aria-hidden="true">
          <b className="absolute inset-y-0 left-0 bg-pink transition-[width] duration-300" style={{ width: `${(answered / n) * 100}%` }} />
        </div>
      </section>

      <article className="grid gap-4" aria-labelledby={`q-${q.qid}`}>
        <p id={`q-${q.qid}`} className="font-head font-medium text-[1.55rem] leading-[1.45] whitespace-pre-line [overflow-wrap:anywhere] max-md:text-[1.35rem]">
          {q.question}
        </p>
        <Choices q={q} onChoose={(ans) => onChoose(q.qid, ans)} />
        {answerError?.qid === q.qid && (
          <FieldError>ยังไม่ได้บันทึกคำตอบข้อนี้ ({errorText(answerError.code, ANSWER_ERROR)}) ลองเลือกอีกครั้ง</FieldError>
        )}
      </article>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button onClick={() => setCur(at - 1)} disabled={at === 0}><Icon name="back" />ข้อก่อน</Button>
        <span className="font-medium text-ink2" aria-live="polite">
          {done ? (last ? "ตอบครบแล้ว ส่งได้เลย" : "ตอบครบแล้ว ส่งได้ที่ข้อสุดท้าย") : `ตอบแล้ว ${answered} จาก ${n} ข้อ`}
        </span>
        {last ? (
          <Button tone="pink" size="lg" disabled={!done || submitting} onClick={onSubmit}>
            {submitting ? "กำลังส่ง…" : done ? `ส่งคำตอบ ${n} ข้อ` : `ยังไม่ได้ตอบ ${n - answered} ข้อ`}
          </Button>
        ) : (
          <Button tone="pink" onClick={() => setCur(at + 1)}>ข้อถัดไป<Icon name="next" /></Button>
        )}
      </div>
      {submitError}

      <div className="grid gap-3 mt-6 pt-5 border-t-2 border-soft">
        {submits.length > 0 && (
          <div className="flex flex-wrap items-center gap-2.5">
            <b className="font-head font-medium">ส่งไปแล้ว</b>
            {submits.slice(-3).map((s) => <Chip key={s.no}>{submitLabel(s)}</Chip>)}
            {lockedCount > 0 && <Button size="sm" onClick={onShowDone}>ดูข้อที่ทำแล้ว {lockedCount} ข้อ</Button>}
            {onShowAnalysis && <Button size="sm" onClick={onShowAnalysis}>ดูผลวิเคราะห์ครั้งล่าสุด</Button>}
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2.5">
          <b className="font-head font-medium">ข้อสอบของเอกสารนี้</b>
          <Chip>ปรนัย {count("mcq")}/{PER_TYPE_MAX}</Chip>
          <Chip>ถูก/ผิด {count("tf")}/{PER_TYPE_MAX}</Chip>
          <Button size="sm" className="ml-auto" disabled={!canAdd} onClick={onAdd}>
            <Icon name="plus" size={20} />{canAdd ? "เพิ่มข้อสอบ" : "ครบทั้งสองชนิดแล้ว"}
          </Button>
        </div>
      </div>
    </div>
  );
}

/** "ครั้งที่ 1 ได้ 3/4 (7 ธ.ค.)" */
export function submitLabel(s: QuizSubmit): string {
  const when = whenShort(s.at);
  return `ครั้งที่ ${s.no} ได้ ${s.score}/${s.total}${when ? ` (${when})` : ""}`;
}

// ---------------------------------------------------------------- ตัวเลือก

const CHOICE =
  "group mb-1 bg-white border-2 border-line rounded-2xl shadow-edge-4 shadow-line cursor-pointer font-medium " +
  "transition-[translate,box-shadow,background-color] duration-[80ms] " +
  "[&:hover:not([aria-pressed=true])]:bg-wash active:translate-y-0.75 active:shadow-edge-1 " +
  "aria-pressed:bg-pink-tint aria-pressed:border-pink-dk aria-pressed:shadow-pink-dk";

function Choices({ q, onChoose }: { q: QuizQuestion; onChoose: (ans: string) => void }) {
  const mine = (q.userAnswer ?? "").toLowerCase();

  if (q.type === "tf") {
    return (
      <div className="grid grid-cols-2 gap-3" role="group" aria-label="ตัวเลือก">
        {([["true", "จริง"], ["false", "เท็จ"]] as const).map(([v, label]) => (
          <button key={v} type="button" aria-pressed={mine === v} onClick={() => onChoose(v)}
            className={`${CHOICE} flex items-center justify-center gap-2 min-h-21 p-2 font-head text-[1.35rem]`}>
            <Icon name="check" size={26} stroke={3} className="hidden group-aria-pressed:block" />
            {label}
          </button>
        ))}
      </div>
    );
  }

  return (
    <div className="grid gap-3" role="group" aria-label="ตัวเลือก">
      {(q.choices ?? []).map((text, j) => {
        const letter = LETTERS[j];
        return (
          <button key={letter} type="button" aria-pressed={mine === letter.toLowerCase()} onClick={() => onChoose(letter)}
            className={`${CHOICE} grid grid-cols-[48px_1fr] gap-3.5 items-center min-h-16.5 py-2 pl-2.5 pr-4.5 text-left text-lg`}>
            <span className="relative size-11 grid place-items-center rounded-full border-2 border-line bg-white font-head font-medium text-lg group-aria-pressed:bg-pink group-aria-pressed:border-pink-dk">
              {letter}
              {/* วงรอบตัวอักษร ขีดเองตอนเลือก (02 §4.5) */}
              <svg viewBox="0 0 62 62" aria-hidden="true" className="absolute -inset-2.25 size-15.5 overflow-visible pointer-events-none">
                <ellipse
                  cx="31" cy="31" rx="27" ry="24" transform="rotate(-8 31 31)"
                  className="fill-none stroke-ink [stroke-width:3] [stroke-linecap:round] [stroke-dasharray:170] [stroke-dashoffset:170] transition-[stroke-dashoffset] duration-[450ms] ease-out group-aria-pressed:[stroke-dashoffset:0]"
                />
              </svg>
            </span>
            <span className="[overflow-wrap:anywhere]">{text}</span>
          </button>
        );
      })}
    </div>
  );
}
