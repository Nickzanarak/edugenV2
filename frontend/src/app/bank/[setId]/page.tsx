// /bank/[setId]  ชุดข้อสอบ (02 §5.10 · ต้องเข้าสู่ระบบ)
import { SetScreen } from "@/features/bank/SetScreen";
import { RequireAuth } from "@/shared/auth/RequireAuth";

export default function SetPage() {
  return (
    <RequireAuth>
      <SetScreen />
    </RequireAuth>
  );
}
