"use client";
// กล่องสถานะ 3 แบบ ใช้รูปแบบเดียวกันทุกหน้า (02 §4.4)
// - ว่าง: บอกว่าทำอะไรได้ + ปุ่ม
// - กำลังทำ: ป้ายนาฬิกา + วินาทีที่ผ่านไป + ขั้นตอน + แถบวิ่ง
// - ไม่สำเร็จ: ไอคอน ! + "…ไม่สำเร็จ" + เหตุ + ปุ่มลองใหม่ (อยู่ในส่วนที่พัง ไม่ทับทั้งหน้า)
// + ชิ้นเล็กที่กล่องเหล่านี้ใช้: ไอคอนใหญ่ (BigIcon) ป้ายหัวกล่อง (Tag) แถบวิ่ง (RunBar) รายการขั้นตอน (Steps)
import { useEffect, useState, type ReactNode } from "react";
import { BTN_ROW } from "./Button";
import { Icon, type IconName } from "./Icon";

export type Tint = "plain" | "blue" | "sun" | "pink" | "sky" | "mint";

// พื้นกล่องว่าง (สีอ่อนของเครื่องมือ) + ขอบประ (สีเข้มของเครื่องมือ)
const TINT: Record<Tint, { box: string; edge: string }> = {
  plain: { box: "bg-wash border-line", edge: "border-line" },
  blue: { box: "bg-blue-tint border-blue", edge: "border-blue" },
  sun: { box: "bg-sun-tint border-sun-dk", edge: "border-sun-dk" },
  pink: { box: "bg-pink-tint border-pink-dk", edge: "border-pink-dk" },
  sky: { box: "bg-sky-tint border-sky-dk", edge: "border-sky-dk" },
  mint: { box: "bg-mint-tint border-mint-dk", edge: "border-mint-dk" },
};

type Fill = "blue" | "sun" | "pink" | "sky" | "mint";
const FILL: Record<Fill, string> = { blue: "bg-blue", sun: "bg-sun", pink: "bg-pink", sky: "bg-sky", mint: "bg-mint" };

/** กรอบของกล่องสถานะ (มุมโค้งใหญ่ เว้นขอบ 36px ของข้างในเรียงลง) */
const BOX = "rounded-4xl p-9 grid gap-4 justify-items-start [&_p]:max-w-[58ch]";

/** ไอคอนใหญ่ 72px ในกล่องมน · className ใส่สีพื้น + สีขอบ เช่น BIG_BLUE */
export function BigIcon({ icon, className }: { icon: IconName; className: string }) {
  return (
    <span className={`size-18 rounded-3xl grid place-items-center border-[2.5px] ${className}`}>
      <Icon name={icon} size={38} stroke={2.2} />
    </span>
  );
}
export const BIG_BLUE = "bg-blue-tint border-blue";

/** ป้ายหัวกล่อง: ไอคอน + คำ (ตัวหนา) */
export function Tag({ icon, className, children }: { icon: IconName; className?: string; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-2 font-head font-semibold text-md${className ? ` ${className}` : ""}`}>
      <Icon name={icon} />{children}
    </span>
  );
}

/** แถบวิ่งตอนรอ: ไม่ผูกกับเปอร์เซ็นต์ เพราะหลังบ้านไม่บอกความคืบหน้าเป็นตัวเลข · full = เต็มแถบ (เสร็จแล้ว) */
export function RunBar({ color = "blue", full = false }: { color?: Fill; full?: boolean }) {
  return (
    <div className="relative w-full h-4.5 rounded-full border-2 border-ink bg-white overflow-hidden">
      <b className={`absolute inset-y-0 left-0 ${FILL[color]} ${full ? "w-full" : "w-[35%] border-x-2 border-ink animate-slide"}`} />
    </div>
  );
}

export function EmptyState({ tint = "blue", icon, title, headingLevel = 2, children, action }: {
  tint?: Tint; icon: IconName; title: string; headingLevel?: 1 | 2; children?: ReactNode; action?: ReactNode;
}) {
  const H = headingLevel === 1 ? "h1" : "h2";
  return (
    <section className={`${BOX} border-2 border-dashed ${TINT[tint].box}`}>
      <BigIcon icon={icon} className={`bg-white ${TINT[tint].edge}`} />
      <H className="text-3xl">{title}</H>
      {children}
      {action}
    </section>
  );
}

export function ErrorState({ tag, title, children, actions, headingLevel = 2 }: {
  tag: string; title: string; children?: ReactNode; actions?: ReactNode; headingLevel?: 1 | 2;
}) {
  const H = headingLevel === 1 ? "h1" : "h2";
  return (
    <section className={`${BOX} bg-bad-tint border-2 border-bad`} role="alert">
      <Tag icon="alert" className="text-bad">{tag}</Tag>
      <H className="text-3xl">{title}</H>
      {children}
      {actions && <div className={BTN_ROW}>{actions}</div>}
    </section>
  );
}

/** วินาทีที่ผ่านไปตั้งแต่ startedAt (เวลา ms หรือข้อความ ISO จากหลังบ้าน) นับใหม่ทุก 1 วินาที */
export function useElapsed(startedAt: number | string | null | undefined): number {
  const start = typeof startedAt === "string" ? Date.parse(startedAt) : startedAt ?? null;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (start == null) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [start]);
  if (start == null || Number.isNaN(start)) return 0;
  return Math.max(0, Math.floor((now - start) / 1000));
}

export type StepState = "wait" | "now" | "done";
export type StepItem = { key: string; label: string; hint?: string; state: StepState };

const STEP_WORD: Record<StepState, string> = { wait: "รอ", now: "กำลังทำ", done: "เสร็จ" };

// วงกลมหน้าแต่ละขั้น: รอ = ขอบเทา · กำลังทำ = ขอบดำหนา เต้นเบา ๆ · เสร็จ = พื้นสี + ✓ ขีดเอง
const DOT: Record<StepState, string> = {
  wait: "border-[2.5px] border-line bg-white",
  now: "border-3 border-ink bg-white animate-beat",
  done: "border-[2.5px] border-ink",
};

/** รายการขั้นตอน: ขั้นที่ทำอยู่จุดเต้น ขั้นที่เสร็จขีด ✓ · มีคำ "รอ / กำลังทำ / เสร็จ" กำกับเสมอ */
export function Steps({ items, color = "mint" }: { items: StepItem[]; color?: Fill }) {
  return (
    <ol className="grid gap-3 w-full">
      {items.map((s) => (
        <li key={s.key} className="grid grid-cols-[40px_1fr_auto] gap-3.5 items-center font-medium">
          <span className={`size-10 rounded-full grid place-items-center ${DOT[s.state]} ${s.state === "done" ? FILL[color] : ""}`}>
            <Icon
              name="check" size={22} stroke={3}
              className={s.state === "done"
                ? "[&_path]:[stroke-dasharray:30] [&_path]:[stroke-dashoffset:30] [&_path]:animate-draw"
                : "opacity-0"}
            />
          </span>
          <span>
            <b className={s.state === "now" ? "font-semibold" : undefined}>{s.label}</b>
            {s.hint && <><br /><small className="text-ink2 font-normal text-sm">{s.hint}</small></>}
          </span>
          <span className={s.state === "now" ? "text-sm text-ink font-semibold" : "text-sm text-ink2"}>{STEP_WORD[s.state]}</span>
        </li>
      ))}
    </ol>
  );
}

export function RunningState({ label, startedAt, title, steps, color = "blue", children }: {
  label: string; startedAt: number | string | null | undefined; title: string;
  steps?: StepItem[]; color?: Fill; children?: ReactNode;
}) {
  const sec = useElapsed(startedAt);
  return (
    <section className={`${BOX} bg-white border-2 border-line`} aria-live="polite">
      <Tag icon="clock">{label} ผ่านไป {sec} วินาที</Tag>
      <h2 className="text-3xl">{title}</h2>
      <RunBar color={color} />
      {steps && <Steps items={steps} color={color} />}
      {children}
    </section>
  );
}
