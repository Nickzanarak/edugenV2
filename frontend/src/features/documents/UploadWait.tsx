"use client";
// หน้ารออัปโหลด (02 §5.3) · สภาพหนึ่งของหน้าแรก
// อัปโหลดเป็นคำขอเดียว หลังบ้านตอบครั้งเดียวตอนเสร็จ → ขั้นบนจอ "เดินตามเวลาโดยประมาณ" ไม่ใช่ความคืบหน้าจริง
// - ขั้นสุดท้าย (บันทึก) ห้ามติ๊กเองจนกว่าได้คำตอบ · ได้คำตอบแล้วติ๊กครบทุกขั้น
// - ไม่โชว์ตัวเลขที่ยังไม่รู้ (จำนวนหน้า / หน้ามีรูป)
import { ButtonLink } from "@/shared/ui/Button";
import { Chip } from "@/shared/ui/Chip";
import { BIG_BLUE, BigIcon, ErrorState, RunBar, Steps, Tag, useElapsed, type StepItem, type StepState } from "@/shared/ui/StatusBox";

// กล่องกลางหน้า (แคบ) · ของข้างในเรียงลง ห่างกัน 22px ชิดซ้าย
const PAGE = "wrap max-w-narrow pt-14 pb-30";
const BOX = "grid gap-5.5 justify-items-start";

export type UploadKind = "pdf" | "text";

type Plan = { key: string; label: string; hint: string; doneAfter: number | null }[];

// doneAfter = วินาทีที่ถือว่าขั้นนี้น่าจะเสร็จ (ประมาณจากเวลาที่วัดจริง: bio 4.5 วิ · automata 26 วิ)
// null = รอคำตอบจากหลังบ้าน
const PDF_PLAN: Plan = [
  { key: "text", label: "อ่านข้อความ", hint: "ดึงข้อความจากทุกหน้า", doneAfter: 2 },
  { key: "img", label: "อ่านรูปในไฟล์", hint: "หน้าที่มีรูปส่งให้ AI อ่าน", doneAfter: 6 },
  { key: "chunk", label: "แบ่งเนื้อหาเป็นเรื่อง", hint: "หาว่าแต่ละเรื่องอยู่หน้าไหน ขั้นนี้นานสุด", doneAfter: null },
  { key: "save", label: "บันทึกเอกสาร", hint: "เก็บไว้ในเอกสารของฉัน", doneAfter: null },
];
const TEXT_PLAN: Plan = [
  { key: "text", label: "อ่านข้อความ", hint: "แบ่งข้อความเป็นหน้าย่อย", doneAfter: 1 },
  { key: "chunk", label: "แบ่งเนื้อหาเป็นเรื่อง", hint: "หาว่าแต่ละเรื่องอยู่ตรงไหน", doneAfter: null },
  { key: "save", label: "บันทึกเอกสาร", hint: "เก็บไว้ในเอกสารของฉัน", doneAfter: null },
];

/** สถานะของแต่ละขั้นตามเวลาที่ผ่านไป · ขั้นแรกที่ยังไม่เสร็จ = กำลังทำ ที่เหลือ = รอ */
export function stepsAt(kind: UploadKind, sec: number, finished: boolean): StepItem[] {
  const plan = kind === "pdf" ? PDF_PLAN : TEXT_PLAN;
  let nowGiven = false;
  return plan.map((p) => {
    let state: StepState;
    if (finished || (p.doneAfter != null && sec >= p.doneAfter)) state = "done";
    else if (!nowGiven) { state = "now"; nowGiven = true; }
    else state = "wait";
    return { key: p.key, label: p.label, hint: p.hint, state };
  });
}

export function UploadRunning({ kind, name, startedAt, finished }: {
  kind: UploadKind; name: string; startedAt: number; finished: boolean;
}) {
  const sec = useElapsed(startedAt);
  return (
    <main className={PAGE}>
      <div className={BOX} aria-live="polite">
        <BigIcon icon={kind === "pdf" ? "file" : "type"} className={BIG_BLUE} />
        <h1 className="text-[2.1rem]">กำลังเตรียมเอกสาร</h1>
        <Chip wrap>{name}</Chip>
        <Tag icon="clock">ผ่านไป {sec} วินาที</Tag>
        <RunBar full={finished} />
        <Steps items={stepsAt(kind, sec, finished)} />
        <p className="text-ink2">
          {kind === "pdf"
            ? "ส่วนใหญ่ไม่ถึงครึ่งนาที เล่มหนาหรือไฟล์สแกนอาจถึง 2 นาที เสร็จแล้วจะพาไปหน้าเอกสารเอง"
            : "ปกติใช้เวลาไม่กี่วินาที เสร็จแล้วจะพาไปหน้าเอกสารเอง"}
        </p>
      </div>
    </main>
  );
}

export function UploadDone({ docId, topicCount }: { docId: string; topicCount: number }) {
  return (
    <main className={PAGE}>
      <div className={BOX} aria-live="polite">
        <BigIcon icon="check" className="bg-mint border-mint-dk animate-pop-in" />
        <h1 className="text-[2.1rem]">เอกสารพร้อมแล้ว</h1>
        <p>แบ่งได้ {topicCount} เรื่อง กำลังพาไปหน้าเอกสาร</p>
        <ButtonLink tone="blue" size="lg" href={`/docs/${docId}/summary`}>ไปหน้าเอกสาร</ButtonLink>
      </div>
    </main>
  );
}

export function UploadFailed({ tag, title, body, actions }: {
  tag: string; title: string; body: string; actions: React.ReactNode;
}) {
  return (
    <main className={PAGE}>
      <ErrorState tag={tag} title={title} headingLevel={1} actions={actions}>
        <p>{body}</p>
        <p className="text-sm">ยังไม่มีอะไรถูกบันทึก</p>
      </ErrorState>
    </main>
  );
}
