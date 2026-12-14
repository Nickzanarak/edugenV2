"use client";
// ฟอร์มเพิ่มข้อเอง / แก้ข้อ (02 §5.10 · B5 B6 · ฟอร์มเดียวกัน แก้ = เปิดแทนที่ข้อนั้นในที่เดิม)
// - ชนิด ปรนัย / ถูก-ผิด · โจทย์ · ตัวเลือก 2–6 เพิ่ม/ลบได้ · เลือกข้อที่ถูก · คำอธิบาย (ไม่บังคับ)
// - ตรวจก่อนส่ง แล้วบอกใต้ฟอร์ม (B5) · หลังบ้านตรวจซ้ำ (bad_question) · โจทย์คล้ายข้อในชุด = duplicate
// - ตัวเลือกว่างต้องกรอกหรือลบช่องทิ้งก่อน: หลังบ้านตัดช่องว่างแล้วเลื่อนตัวอักษร ข้อที่ถูกจะชี้ผิดตัว
// - สลับชนิดไปมา ตัวเลือกปรนัยที่พิมพ์ไว้ยังอยู่
import { useMutation } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { errorText } from "@/shared/api/errors";
import { Button } from "@/shared/ui/Button";
import { Icon } from "@/shared/ui/Icon";
import { FieldError } from "@/shared/ui/Notice";
import {
  addManual, CHOICE_LETTERS, CHOICE_TEXT_MAX, EXPLAIN_MAX, MAX_CHOICES, MIN_CHOICES, QUESTION_TEXT_MAX, updateQuestion,
  type BankQuestion, type BankQuestionType, type QuestionDraft,
} from "./api";

const SAVE_ERROR: Record<string, string> = {
  bad_question: "ข้อมูลข้อสอบไม่ถูกต้อง ตรวจโจทย์ ตัวเลือก และข้อที่ถูกอีกครั้ง",
  bad_request: "ข้อมูลข้อสอบไม่ถูกต้อง ตรวจโจทย์ ตัวเลือก และข้อที่ถูกอีกครั้ง",
  duplicate: "ชุดนี้มีข้อที่โจทย์คล้ายกันอยู่แล้ว",
  set_not_found: "ไม่พบชุดนี้แล้ว อาจถูกลบไป",
  question_not_found: "ไม่พบข้อนี้แล้ว อาจถูกลบไป",
  network: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ตรวจสอบอินเทอร์เน็ตแล้วกดใหม่",
  server: "เซิร์ฟเวอร์ขัดข้อง กดใหม่อีกครั้ง",
};

const FIELD = "w-full px-3.5 py-2.5 bg-white border-2 rounded-md text-[1.02rem]";
const LABEL = "font-head font-medium";

// ปุ่มเลือกชนิด (วิทยุหน้าตาเป็นเม็ด): ตัวที่เลือกพื้นฟ้าอ่อนขอบน้ำเงิน
const PILL =
  "inline-flex items-center gap-2 min-h-11 px-4 mb-0.75 bg-white border-2 border-line rounded-md shadow-edge-3 shadow-line " +
  "font-head font-medium cursor-pointer peer-checked:bg-blue-tint peer-checked:border-blue peer-checked:shadow-blue " +
  "peer-focus-visible:outline-3 peer-focus-visible:outline-blue peer-focus-visible:outline-offset-3";

type Problem = "question" | "choices" | "answer" | null;

const PROBLEM_TEXT: Record<Exclude<Problem, null>, Record<BankQuestionType, string>> = {
  question: { mcq: "กรอกโจทย์ก่อน", tf: "กรอกโจทย์ก่อน" },
  choices: { mcq: "กรอกตัวเลือกให้ครบทุกช่อง หรือกดลบช่องที่ไม่ใช้", tf: "" },
  answer: { mcq: "เลือกข้อที่ถูก (กดวงกลมหน้าตัวเลือก)", tf: "เลือกว่าข้อความนี้จริงหรือเท็จ" },
};

export function QuestionForm({ setId, editing, number, onSaved, onCancel }: {
  setId: string;
  /** ข้อที่กำลังแก้ · ไม่มี = เพิ่มข้อใหม่ */
  editing?: BankQuestion;
  /** เลขข้อที่กำลังแก้ (หัวฟอร์ม "แก้ข้อ 3") */
  number?: number;
  onSaved: (q: BankQuestion) => void;
  onCancel: () => void;
}) {
  const id = useId();
  const [type, setType] = useState<BankQuestionType>(editing?.type ?? "mcq");
  const [question, setQuestion] = useState(editing?.question ?? "");
  const [choices, setChoices] = useState<string[]>(
    editing?.type === "mcq" && editing.choices?.length ? editing.choices : ["", "", "", ""],
  );
  const [mcqAnswer, setMcqAnswer] = useState<number | null>(() => {
    if (editing?.type !== "mcq") return null;
    const i = CHOICE_LETTERS.indexOf(editing.answer);
    return i >= 0 ? i : null;
  });
  const [tfAnswer, setTfAnswer] = useState<"true" | "false" | null>(
    editing?.type === "tf" ? (editing.answer.toLowerCase() === "true" ? "true" : "false") : null,
  );
  const [explain, setExplain] = useState(editing?.explain ?? "");
  const [problem, setProblem] = useState<Problem>(null);
  const first = useRef<HTMLTextAreaElement>(null);
  const box = useRef<HTMLFormElement>(null);

  // เปิดฟอร์มแล้วเลื่อนจอมาหา + โฟกัสช่องโจทย์
  useEffect(() => {
    box.current?.scrollIntoView({ block: "nearest" });
    first.current?.focus({ preventScroll: true });
  }, []);

  const save = useMutation({
    mutationFn: (draft: QuestionDraft) =>
      editing ? updateQuestion(setId, editing.qId, draft) : addManual(setId, draft),
    onSuccess: onSaved,
  });

  function check(): Problem {
    if (!question.trim()) return "question";
    if (type === "mcq") {
      if (choices.some((c) => !c.trim())) return "choices";
      if (mcqAnswer === null || mcqAnswer >= choices.length) return "answer";
    } else if (tfAnswer === null) {
      return "answer";
    }
    return null;
  }

  function submit() {
    const p = check();
    setProblem(p);
    if (p) return;
    save.mutate({
      type,
      question: question.trim(),
      choices: type === "mcq" ? choices.map((c) => c.trim()) : null,
      answer: type === "mcq" ? CHOICE_LETTERS[mcqAnswer ?? 0] : (tfAnswer ?? "true"),
      explain: explain.trim(),
    });
  }

  function edit<T>(fn: (v: T) => void) {
    return (v: T) => { fn(v); setProblem(null); save.reset(); };
  }

  function removeChoice(i: number) {
    setChoices((cs) => cs.filter((_, j) => j !== i));
    setMcqAnswer((a) => (a === null || a === i ? null : a > i ? a - 1 : a));
    setProblem(null);
  }

  const busy = save.isPending;
  const title = editing ? `แก้ข้อ ${number ?? ""}`.trim() : "เพิ่มข้อสอบเองลงชุดนี้";

  return (
    <form
      ref={box}
      aria-labelledby={`${id}-h`}
      className="grid gap-4 p-6 rounded-3xl border-[2.5px] border-blue shadow-edge-6 shadow-blue bg-white scroll-mt-24 scroll-mb-6 max-sm:p-4.5"
      onSubmit={(e) => { e.preventDefault(); if (!busy) submit(); }}
    >
      <h2 id={`${id}-h`} className="text-[1.35rem]">{title}</h2>

      <fieldset className="flex flex-wrap gap-2.5">
        <legend className="sr-only">ชนิดข้อสอบ</legend>
        {(["mcq", "tf"] as const).map((t) => (
          <label key={t} className="relative">
            <input type="radio" name={`${id}-type`} checked={type === t} onChange={() => edit(setType)(t)}
              className="peer absolute opacity-0 size-0" />
            <span className={PILL}>
              {type === t && <Icon name="check" size={18} stroke={3} />}
              {t === "mcq" ? "ปรนัย" : "ถูก/ผิด"}
            </span>
          </label>
        ))}
      </fieldset>

      <div className="grid gap-1.5">
        <label htmlFor={`${id}-q`} className={LABEL}>โจทย์</label>
        <textarea
          id={`${id}-q`} ref={first} rows={2} value={question} maxLength={QUESTION_TEXT_MAX}
          placeholder={type === "mcq" ? "พิมพ์โจทย์" : "พิมพ์ข้อความที่ให้ตอบว่าจริงหรือเท็จ"}
          onChange={(e) => edit(setQuestion)(e.target.value)}
          aria-invalid={problem === "question" || undefined}
          className={`${FIELD} resize-y ${problem === "question" ? "border-bad" : "border-line"}`}
        />
      </div>

      {type === "mcq" ? (
        <fieldset className="grid gap-2">
          <legend className={`${LABEL} mb-2`}>
            ตัวเลือก <span className="font-body font-normal text-ink2 text-sm">กดวงกลมหน้าข้อที่ถูก</span>
          </legend>
          {choices.map((c, i) => {
            const letter = CHOICE_LETTERS[i];
            const right = mcqAnswer === i;
            return (
              <div key={i}
                className={
                  "grid grid-cols-[auto_28px_1fr_auto] gap-2.5 items-center px-2.5 py-1.5 rounded-lg border-2 " +
                  (right ? "bg-good-tint border-good" : "border-transparent")
                }>
                <input
                  type="radio" name={`${id}-right`} checked={right} onChange={() => edit(setMcqAnswer)(i)}
                  aria-label={`${letter} เป็นข้อที่ถูก`} className="size-5.5 accent-good cursor-pointer"
                />
                <span className="font-head font-medium text-center" aria-hidden="true">{letter}</span>
                <input
                  type="text" value={c} maxLength={CHOICE_TEXT_MAX} aria-label={`ตัวเลือก ${letter}`}
                  onChange={(e) => edit(setChoices)(choices.map((x, j) => (j === i ? e.target.value : x)))}
                  aria-invalid={(problem === "choices" && !c.trim()) || undefined}
                  className={`${FIELD} py-2 ${problem === "choices" && !c.trim() ? "border-bad" : "border-line"}`}
                />
                {choices.length > MIN_CHOICES ? (
                  <Button size="sm" icon aria-label={`ลบตัวเลือก ${letter}`} onClick={() => removeChoice(i)}>
                    <Icon name="x" size={20} />
                  </Button>
                ) : <span className="w-12" />}
              </div>
            );
          })}
          <Button size="sm" className="justify-self-start mt-1" disabled={choices.length >= MAX_CHOICES}
            onClick={() => { setChoices((cs) => [...cs, ""]); setProblem(null); }}>
            <Icon name="plus" size={20} />เพิ่มตัวเลือก (สูงสุด {MAX_CHOICES})
          </Button>
        </fieldset>
      ) : (
        <fieldset className="grid gap-2">
          <legend className={`${LABEL} mb-2`}>ข้อที่ถูก</legend>
          <div className="flex flex-wrap gap-2.5">
            {(["true", "false"] as const).map((v) => (
              <label key={v} className="relative">
                <input type="radio" name={`${id}-tf`} checked={tfAnswer === v} onChange={() => edit(setTfAnswer)(v)}
                  className="peer absolute opacity-0 size-0" />
                <span className={PILL}>
                  {tfAnswer === v && <Icon name="check" size={18} stroke={3} />}
                  {v === "true" ? "จริง" : "เท็จ"}
                </span>
              </label>
            ))}
          </div>
        </fieldset>
      )}

      <div className="grid gap-1.5">
        <label htmlFor={`${id}-ex`} className={LABEL}>
          คำอธิบายเฉลย <span className="font-body font-normal text-ink2 text-sm">ไม่ใส่ก็ได้</span>
        </label>
        <textarea
          id={`${id}-ex`} rows={2} value={explain} maxLength={EXPLAIN_MAX} placeholder="ทำไมข้อนี้ถึงถูก"
          onChange={(e) => edit(setExplain)(e.target.value)}
          className={`${FIELD} resize-y border-line`}
        />
      </div>

      {problem && <FieldError>{PROBLEM_TEXT[problem][type]}</FieldError>}
      {save.isError && <FieldError>บันทึกไม่สำเร็จ · {errorText(save.error, SAVE_ERROR)}</FieldError>}

      <div className="flex flex-wrap gap-3">
        <Button tone="blue" type="submit" disabled={busy}>{busy ? "กำลังบันทึก…" : "บันทึกข้อนี้"}</Button>
        <Button onClick={onCancel} disabled={busy}>ยกเลิก</Button>
      </div>
    </form>
  );
}
