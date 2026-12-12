// วันที่แบบไทย (พ.ศ.) ที่ทุกหน้าใช้
const MONTHS = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."];

function toDate(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

const pad = (n: number) => String(n).padStart(2, "0");
export const timeOf = (d: Date) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;

/** "8 ธ.ค. 2569" (หัวเอกสาร: วันที่อัปโหลด) */
export function thaiDate(iso: string | null | undefined): string {
  const d = toDate(iso);
  return d ? `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear() + 543}` : "";
}

/** "วันนี้ 10:15" / "เมื่อวาน" / "7 ธ.ค." / "28 พ.ย. 68" (รายการเอกสาร: ใช้ล่าสุดเมื่อไหร่) */
export function whenShort(iso: string | null | undefined, now: Date = new Date()): string {
  const d = toDate(iso);
  if (!d) return "";
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(now) - day(d)) / 86_400_000);
  if (diff === 0) return `วันนี้ ${timeOf(d)}`;
  if (diff === 1) return "เมื่อวาน";
  const base = `${d.getDate()} ${MONTHS[d.getMonth()]}`;
  return d.getFullYear() === now.getFullYear() ? base : `${base} ${String(d.getFullYear() + 543).slice(-2)}`;
}
