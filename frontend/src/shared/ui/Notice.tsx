// ข้อความแจ้งสั้นในหน้า · มีไอคอน + คำเสมอ ไม่บอกด้วยสีอย่างเดียว (กฎโปรเจกเตอร์)
// - FieldError: error ใต้ช่องกรอก/ปุ่ม (ตัวแดง)
// - ErrorBox: กล่องแดงเล็ก (ในฟอร์ม/ป๊อปอัป)
// - NoteBox: กล่องเทา บอกข้อมูลเสริม
// - WarnLine: บรรทัดเตือนที่ไม่ใช่ความพัง (เช่น รูปบางหน้าอ่านไม่สำเร็จ)
import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

export function FieldError({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <p className={`flex gap-2 items-start text-bad font-semibold${className ? ` ${className}` : ""}`} role="alert">
      <Icon name="alert" size={22} className="mt-0.75" />
      {children}
    </p>
  );
}

export function ErrorBox({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-2.5 items-start px-3.5 py-3 rounded-lg bg-bad-tint border-2 border-bad text-bad font-semibold" role="alert">
      <Icon name="alert" />
      <span>{children}</span>
    </div>
  );
}

export function NoteBox({ icon, children }: { icon: IconName; children: ReactNode }) {
  return (
    <p className="flex gap-3 items-start px-4 py-3 rounded-lg bg-wash border-2 border-line font-medium">
      <Icon name={icon} className="mt-0.5" />
      <span>{children}</span>
    </p>
  );
}

export function WarnLine({ children }: { children: ReactNode }) {
  return (
    <p className="flex gap-2 items-start mt-2.5 font-medium">
      <Icon name="alert" className="mt-0.75 text-bad" />
      <span>{children}</span>
    </p>
  );
}
