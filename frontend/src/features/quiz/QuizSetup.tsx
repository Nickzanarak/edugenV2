"use client";
// ฟอร์มตั้งค่าข้อสอบ (02 §5.7): ชนิด · รูปแบบ · ระดับ · จำนวนตัวเลือก · จำนวนข้อ
// - ยังไม่มีข้อสอบ = หัว "ยังไม่มีข้อสอบ เริ่มสร้างกันเลย" ไม่มีปุ่มยกเลิก · มีแล้ว = "เพิ่มข้อสอบ" + "ยกเลิก"
// - ชนิดที่ครบ 15 ข้อกดไม่ได้ · จำนวนข้อเกินที่เหลือไม่ได้ (หลังบ้านกันซ้ำด้วย quota_full)
import { useState, type ReactNode } from "react";
import { Button, BTN_ROW } from "@/shared/ui/Button";
import { Icon } from "@/shared/ui/Icon";
import { NoteBox } from "@/shared/ui/Notice";
import {
  DIFF_TH, PER_TYPE_MAX, roomLeft, TYPE_TH,
  type Difficulty, type QuizMode, type QuizQuestion, type QuizSettings, type QuizType,
} from "./api";

// คำอธิบายระดับ เปลี่ยนตามรูปแบบ (02 §5.7 ตาราง C2)
const DIFF_HINT: Record<QuizMode, Record<Difficulty, string>> = {
  source: { easy: "เน้นความจำและทบทวน", medium: "ผสมผสานประยุกต์ความเข้าใจ", hard: "ต้องคิดวิเคราะห์" },
  applied: { easy: "เปลี่ยนตัวเลขจากในเอกสาร", medium: "ใช้กับสถานการณ์จริง", hard: "ต้องคิดหลายขั้น" },
};

const TYPE_HINT: Record<QuizType, string> = { mcq: "เลือกคำตอบที่ถูก", tf: "บอกว่าจริงหรือเท็จ" };
const QUICK = [3, 5, 10, 15];

const TILES_2 = "grid grid-cols-2 gap-3.5 max-sm:grid-cols-1";
const TILES_3 = "grid grid-cols-3 gap-3.5 max-sm:grid-cols-1";

export function QuizSetup({ questions, initial, empty, pending, error, onStart, onCancel }: {
  questions: QuizQuestion[];
  initial: QuizSettings;
  /** ยังไม่มีข้อสอบเลย */
  empty: boolean;
  pending: boolean;
  error?: ReactNode;
  onStart: (s: QuizSettings) => void;
  onCancel?: () => void;
}) {
  const room: Record<QuizType, number> = { mcq: roomLeft(questions, "mcq"), tf: roomLeft(questions, "tf") };
  const firstType: QuizType = room[initial.type] > 0 ? initial.type : room.mcq > 0 ? "mcq" : "tf";

  const [type, setType] = useState<QuizType>(firstType);
  const [mode, setMode] = useState<QuizMode>(initial.mode);
  const [difficulty, setDifficulty] = useState<Difficulty>(initial.difficulty);
  const [choices, setChoices] = useState(initial.choices);
  const [wanted, setWanted] = useState(initial.count);

  const left = room[type];
  const count = Math.max(1, Math.min(wanted, left));
  const full = room.mcq === 0 && room.tf === 0;

  return (
    <form
      className="grid gap-6"
      onSubmit={(e) => {
        e.preventDefault();
        if (left > 0 && !pending) onStart({ type, mode, difficulty, choices, count });
      }}
    >
      <div className="grid gap-1.5">
        <h2>{empty ? "ยังไม่มีข้อสอบ เริ่มสร้างกันเลย" : "เพิ่มข้อสอบ"}</h2>
        {empty && <p className="text-ink2">EduGen จะออกข้อสอบจากเนื้อหาในเอกสารนี้ ใช้เวลาราว 20 วินาที</p>}
      </div>

      {full && <NoteBox icon="check">ข้อสอบของเอกสารนี้ครบ {PER_TYPE_MAX} ข้อทั้งสองชนิดแล้ว</NoteBox>}

      <Group legend="ชนิดข้อสอบ">
        <div className={TILES_2}>
          {(["mcq", "tf"] as const).map((t) => (
            <Tile
              key={t} name="quiz-type" checked={type === t} disabled={room[t] === 0} onPick={() => setType(t)}
              title={TYPE_TH[t]}
              hint={room[t] === 0 ? `ครบ ${PER_TYPE_MAX} ข้อแล้ว` : `${TYPE_HINT[t]} สร้างได้อีก ${room[t]} ข้อ`}
            />
          ))}
        </div>
      </Group>

      <Group legend="รูปแบบคำถาม">
        <div className={TILES_2}>
          <Tile name="quiz-mode" checked={mode === "source"} onPick={() => setMode("source")}
            title="ถามจากเนื้อหา" hint="ถามสิ่งที่อยู่ในเอกสาร" />
          <Tile name="quiz-mode" checked={mode === "applied"} onPick={() => setMode("applied")}
            title="ประยุกต์" hint="นำเนื้อหาไปใช้กับโจทย์ใหม่ รอนานกว่าราว 2–3 เท่า" />
        </div>
      </Group>

      <Group legend="ระดับความยาก">
        <div className={TILES_3}>
          {(["easy", "medium", "hard"] as const).map((d) => (
            <Tile key={d} name="quiz-diff" checked={difficulty === d} onPick={() => setDifficulty(d)}
              title={DIFF_TH[d]} hint={DIFF_HINT[mode][d]} />
          ))}
        </div>
      </Group>

      {type === "mcq" && (
        <Group legend={<>จำนวนตัวเลือก <span className="font-body font-normal text-sm text-ink2">ยิ่งเยอะยิ่งเดายาก</span></>}>
          <div className={TILES_3}>
            {[4, 5, 6].map((n) => (
              <Tile key={n} name="quiz-choices" compact checked={choices === n} onPick={() => setChoices(n)}
                title={`${n} ตัวเลือก`} />
            ))}
          </div>
        </Group>
      )}

      <Group legend="จำนวนข้อ">
        <div className="flex flex-wrap items-center gap-3.5">
          <Button icon size="lg" aria-label="ลดจำนวน" disabled={count <= 1}
            onClick={() => setWanted(count - 1)}><Icon name="minus" size={26} stroke={3} /></Button>
          <output className="font-head font-medium text-[2rem] min-w-[2.2ch] text-center" aria-live="polite">{count}</output>
          <Button icon size="lg" aria-label="เพิ่มจำนวน" disabled={count >= left}
            onClick={() => setWanted(count + 1)}><Icon name="plus" size={26} stroke={3} /></Button>
          <span className="flex flex-wrap items-center gap-2 ml-2">
            <span className="text-sm text-ink2">เลือกเร็ว</span>
            {QUICK.map((n) => (
              <Button key={n} size="sm" disabled={n > left} aria-pressed={count === n} onClick={() => setWanted(n)}
                className="aria-pressed:bg-pink-tint aria-pressed:border-pink-dk aria-pressed:shadow-pink-dk">
                {n}
              </Button>
            ))}
          </span>
        </div>
        <p className="text-sm text-ink2">สร้างได้อีก {left} ข้อ (รวมสูงสุด {PER_TYPE_MAX} ข้อต่อชนิด)</p>
      </Group>

      {error}

      <div className={BTN_ROW}>
        <Button tone="pink" size="lg" type="submit" disabled={left === 0 || pending}>
          {pending ? "กำลังเริ่ม…" : <><Icon name="spark" />สร้างข้อสอบ {count} ข้อ</>}
        </Button>
        {onCancel && <Button size="lg" onClick={onCancel} disabled={pending}>ยกเลิก</Button>}
      </div>
    </form>
  );
}

function Group({ legend, children }: { legend: ReactNode; children: ReactNode }) {
  return (
    <fieldset className="grid gap-2.5 min-w-0">
      <legend className="font-head font-medium text-xl mb-2.5">{legend}</legend>
      {children}
    </fieldset>
  );
}

/** ก้อนตัวเลือกแบบวิทยุ: เลือกแล้วพื้นชมพู + จุดหน้าชื่อ · กดไม่ได้ = พื้นเทา ขอบประ */
function Tile({ name, checked, disabled = false, onPick, title, hint, compact = false }: {
  name: string; checked: boolean; disabled?: boolean; onPick: () => void; title: string; hint?: string; compact?: boolean;
}) {
  return (
    <label className="group relative block">
      <input type="radio" name={name} checked={checked && !disabled} disabled={disabled} onChange={onPick}
        className="peer absolute opacity-0 size-0" />
      <span
        className={
          "grid content-start gap-0.5 mb-1 bg-white border-2 border-line rounded-2xl shadow-edge-4 shadow-line cursor-pointer " +
          (compact ? "px-4 py-2.5 " : "px-4.5 py-3.5 min-h-21 ") +
          "peer-checked:bg-pink-tint peer-checked:border-pink-dk peer-checked:shadow-pink-dk " +
          "peer-focus-visible:outline-3 peer-focus-visible:outline-blue peer-focus-visible:outline-offset-3 " +
          "peer-disabled:bg-off peer-disabled:border-dashed peer-disabled:shadow-none peer-disabled:cursor-not-allowed"
        }
      >
        <b className="flex items-center gap-2 font-head font-medium text-xl">
          <span className="hidden size-3.5 shrink-0 rounded-full bg-pink border-2 border-ink group-has-checked:inline-block" aria-hidden="true" />
          {title}
        </b>
        {hint && <small className="text-sm font-medium text-ink2 group-has-disabled:text-ink">{hint}</small>}
      </span>
    </label>
  );
}
