// ที่วางชั่วคราวของหน้าที่ยังไม่ได้ทำ (สรุป ข้อสอบ ถาม-ตอบ โน้ต คลัง) · รอบ 4ข แทนที่ทีละหน้าแล้วลบไฟล์นี้
import { EmptyState, type Tint } from "@/shared/ui/StatusBox";
import type { IconName } from "@/shared/ui/Icon";

export function TabPlaceholder({ name, icon, tint }: { name: string; icon: IconName; tint: Tint }) {
  return (
    <EmptyState tint={tint} icon={icon} title={`หน้า${name}กำลังสร้าง`}>
      <p>หน้านี้ทำในรอบถัดไป (4ข)</p>
    </EmptyState>
  );
}
