// ไอคอนเส้น วาดเอง (02 §4.4) · ไม่ใช้อีโมจิ เพราะแต่ละเครื่องวาดไม่เหมือนกัน และสีอีโมจิตีกับสีเครื่องมือ
// 21 ตัวแรกมาจากภาพตัวอย่าง (mockups/v2/app.js ตัวแปร ICONS) · retry minus eye eyeOff download เพิ่มในแชท 4
import type { ReactNode } from "react";

const PATHS = {
  sum: <><path d="M7 3h7l5 5v13H7z" /><path d="M14 3v5h5M10 12h6M10 16h6" /></>,
  quiz: <><rect x="3.5" y="3.5" width="17" height="17" rx="3.5" /><path d="m8 12.5 3 3 5-6.5" /></>,
  qa: <><path d="M4 5h16v11H10l-6 4.5z" /><path d="M8.5 10.5h.01M12 10.5h.01M15.5 10.5h.01" strokeWidth={3.2} /></>,
  note: <><path d="M4 20h4L19.5 8.5l-4-4L4 16z" /><path d="m13.5 6.5 4 4" /></>,
  back: <path d="m14.5 6-6 6 6 6" />,
  next: <path d="m9.5 6 6 6-6 6" />,
  down: <path d="m6 9.5 6 6 6-6" />,
  plus: <path d="M12 5v14M5 12h14" />,
  minus: <path d="M5 12h14" />,
  upload: <><path d="M12 15V4.5M7.5 9 12 4.5 16.5 9" /><path d="M4.5 14.5V19.5h15v-5" /></>,
  download: <><path d="M12 4.5V15M7.5 10.5 12 15l4.5-4.5" /><path d="M4.5 14.5V19.5h15v-5" /></>,
  check: <path d="M4.5 12.5l5 5L19.5 7" />,
  x: <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" />,
  find: <><circle cx="11" cy="11" r="6.5" /><path d="m20 20-4.2-4.2M8.5 11h5" /></>,
  save: <path d="M6.5 3.5h11v17l-5.5-3.8-5.5 3.8z" />,
  more: <path d="M6 12h.01M12 12h.01M18 12h.01" strokeWidth={3.6} />,
  alert: <><circle cx="12" cy="12" r="9" /><path d="M12 7.5v5.5M12 16.5h.01" /></>,
  file: <><path d="M7 3h7l5 5v13H7z" /><path d="M14 3v5h5" /></>,
  type: <path d="M5 6.5V4.5h14v2M12 4.5v15M9 19.5h6" />,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3.5 2" /></>,
  trash: <path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13" />,
  pen: <path d="M4 20h4L19.5 8.5l-4-4L4 16z" />,
  spark: <path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6" />,
  retry: <><path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3" /><path d="M19.5 4.5v4h-4" /></>,
  // ตาเปิด = กดแล้วเห็นรหัสผ่าน · ตามีขีด = กดแล้วซ่อน (หน้าเข้าสู่ระบบ เพิ่ม 2026-12-13)
  eye: <><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" /><circle cx="12" cy="12" r="3" /></>,
  eyeOff: <><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" /><circle cx="12" cy="12" r="3" /><path d="M4 4l16 16" /></>,
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof PATHS;

/**
 * size = กว้าง/สูง (px) · stroke = ความหนาเส้น · ใส่เป็นค่าของ svg ไม่ใช่คลาส จึงไม่ชนกับคลาสที่ส่งมา
 * className ใช้ใส่ระยะ/สี เช่น "mt-0.5 text-bad"
 */
export function Icon({ name, size = 24, stroke = 2.4, className }: {
  name: IconName; size?: number; stroke?: number; className?: string;
}) {
  return (
    <svg
      className={className ? `flex-none ${className}` : "flex-none"}
      width={size} height={size} viewBox="0 0 24 24"
      fill="none" stroke="currentColor" strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round"
      aria-hidden="true" focusable="false"
    >
      {PATHS[name]}
    </svg>
  );
}
