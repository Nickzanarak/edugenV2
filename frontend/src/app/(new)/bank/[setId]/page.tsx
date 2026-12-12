// /bank/[setId]  ชุดข้อสอบ · ทำในรอบ 4ข (ตอนนี้เป็นที่วางชั่วคราว)
import { TabPlaceholder } from "@/features/documents/TabPlaceholder";
import { RequireAuth } from "@/shared/auth/RequireAuth";

export default function SetPage() {
  return (
    <RequireAuth>
      <main className="pt-5.5 pb-30"><div className="wrap max-w-page"><TabPlaceholder name="ชุดข้อสอบ" icon="save" tint="blue" /></div></main>
    </RequireAuth>
  );
}
