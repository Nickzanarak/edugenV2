// ป้ายมน (02 §4.4) · มีคำเสมอ สีเป็นแค่ตัวช่วย ไม่ใช่ตัวบอก (กฎโปรเจกเตอร์)
import type { ReactNode } from "react";

export type ChipColor = "sun" | "pink" | "sky" | "mint" | "blue" | "bad";

const DOT: Record<ChipColor, string> = {
  sun: "bg-sun", pink: "bg-pink", sky: "bg-sky", mint: "bg-mint", blue: "bg-blue", bad: "bg-bad",
};

/** wrap = ข้อความยาวขึ้นบรรทัดใหม่ได้ (เช่น ชื่อไฟล์) · ปกติอยู่บรรทัดเดียว */
export function Chip({ color, wrap = false, children }: { color?: ChipColor; wrap?: boolean; children: ReactNode }) {
  return (
    <span
      className={
        "inline-flex items-center gap-1.5 px-3 py-0.5 border-2 border-line rounded-full text-sm font-medium bg-white " +
        (wrap ? "whitespace-normal [overflow-wrap:anywhere]" : "whitespace-nowrap")
      }
    >
      {color && <span className={`size-2.5 rounded-full border-[1.5px] border-ink ${DOT[color]}`} aria-hidden="true" />}
      {children}
    </span>
  );
}
