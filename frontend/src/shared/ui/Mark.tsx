"use client";
// ขีดปากกาเน้นคำ (02 §4.5): ขีดครั้งเดียวตอนเปิดหน้า 0.7 วิ ไม่วนซ้ำ
// ผู้ใช้ตั้ง "ลดการเคลื่อนไหว" → ขีดเต็มทันที (motion-reduce)
import { useEffect, useState, type ReactNode } from "react";

type MarkColor = "sun" | "pink" | "sky" | "mint";

const INK: Record<MarkColor, string> = {
  sun: "[--c:var(--color-sun)]", pink: "[--c:var(--color-pink)]", sky: "[--c:var(--color-sky)]", mint: "[--c:var(--color-mint)]",
};

// แถบสีกินความสูง 16%–88% ของบรรทัด (เหมือนปากกาเน้นข้อความ) · ยืดจากซ้ายไปขวา
const PEN =
  "px-[.12em] bg-no-repeat box-decoration-clone " +
  "bg-[linear-gradient(transparent_16%,var(--c)_16%,var(--c)_88%,transparent_88%)] " +
  "transition-[background-size] duration-700 ease-[cubic-bezier(.6,0,.2,1)] motion-reduce:bg-size-[100%_100%]";

export function Mark({ color = "sun", delay = 200, children }: { color?: MarkColor; delay?: number; children: ReactNode }) {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const t = window.setTimeout(() => setOn(true), delay);
    return () => window.clearTimeout(t);
  }, [delay]);
  return <span className={`${PEN} ${INK[color]} ${on ? "bg-size-[100%_100%]" : "bg-size-[0%_100%]"}`}>{children}</span>;
}
