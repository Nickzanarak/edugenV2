// ปุ่มก้อน กดแล้วยุบ (02 §4.4) · สูงอย่างน้อย 52px (ปุ่มเล็ก 44px) · ใช้สีของเครื่องมือในหน้านั้น · ปุ่มลบใช้แดงเข้ม
// หน้าตาทั้งหมดอยู่ในไฟล์นี้ (คลาส Tailwind) · ปุ่มแท็บ (role="tab" aria-selected) เป็นสีฟ้าอ่อนเองตอนถูกเลือก
import Link from "next/link";
import type { ButtonHTMLAttributes, ComponentProps } from "react";

export type Tone = "plain" | "blue" | "sun" | "pink" | "sky" | "mint" | "bad";
export type Size = "sm" | "md" | "lg";

type Look = { tone?: Tone; size?: Size; /** ปุ่มไอคอนสี่เหลี่ยม (ไม่มีคำ ต้องมี aria-label) */ icon?: boolean; className?: string };

const BASE =
  "inline-flex items-center justify-center gap-[.5em] font-head font-medium leading-[1.2] no-underline " +
  "border-2 cursor-pointer transition-[translate,box-shadow,background-color] duration-[80ms] ease-out " +
  "hover:not-disabled:brightness-104 " +
  "aria-selected:bg-blue-tint aria-selected:border-blue aria-selected:shadow-blue " +
  "disabled:bg-off disabled:border-off-dk disabled:shadow-off-dk disabled:text-ink2 disabled:cursor-not-allowed";

// สีพื้น / ตัวหนังสือ / ขอบ+เงา (สีเข้มของสีพื้น)
const TONE: Record<Tone, string> = {
  plain: "bg-white text-ink border-line shadow-line",
  blue: "bg-blue text-white border-blue-dk shadow-blue-dk",
  sun: "bg-sun text-ink border-sun-dk shadow-sun-dk",
  pink: "bg-pink text-ink border-pink-dk shadow-pink-dk",
  sky: "bg-sky text-ink border-sky-dk shadow-sky-dk",
  mint: "bg-mint text-ink border-mint-dk shadow-mint-dk",
  bad: "bg-bad text-white border-bad-dk shadow-bad-dk",
};

// ขนาด: ความสูง ตัวหนังสือ มุมโค้ง เงานูน (กดแล้วยุบลงเท่าความสูงเงา)
const SIZE: Record<Size, string> = {
  sm: "min-h-11 mb-0.75 text-sm rounded-md shadow-edge-3 active:not-disabled:translate-y-0.5 active:not-disabled:shadow-edge-1",
  md: "min-h-13 mb-1.25 text-base rounded-xl shadow-edge-5 active:not-disabled:translate-y-1 active:not-disabled:shadow-edge-1",
  lg: "min-h-15.5 mb-1.25 text-xl rounded-2xl shadow-edge-5 active:not-disabled:translate-y-1 active:not-disabled:shadow-edge-1",
};
const PAD: Record<Size, string> = { sm: "px-[.9em] py-[.3em]", md: "px-[1.3em] py-[.5em]", lg: "px-[1.6em] py-[.55em]" };

export function btnClass({ tone = "plain", size = "md", icon = false, className }: Look): string {
  return [BASE, TONE[tone], SIZE[size], icon ? "w-12 p-0" : PAD[size], className].filter(Boolean).join(" ");
}

/** ปุ่มกด · ค่าเริ่ม type="button" (กันกดแล้วส่งฟอร์มโดยไม่ตั้งใจ) */
export function Button({ tone, size, icon, className, type = "button", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & Look) {
  return <button type={type} className={btnClass({ tone, size, icon, className })} {...rest} />;
}

/** ลิงก์ที่หน้าตาเป็นปุ่ม (ไปหน้าอื่น) */
export function ButtonLink({ tone, size, icon, className, ...rest }: ComponentProps<typeof Link> & Look) {
  return <Link className={btnClass({ tone, size, icon, className })} {...rest} />;
}

/** แถวปุ่ม: ห่างกัน 12px ล้นแล้วขึ้นบรรทัดใหม่ */
export const BTN_ROW = "flex flex-wrap items-center gap-3";
