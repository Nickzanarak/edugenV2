// บัตรผ่านที่แนบไปกับทุกคำขอ
// - ล็อกอินจริง: ขอบัตรจาก Firebase ทุกครั้งที่เรียก API · getIdToken() ต่ออายุเองถ้าบัตรใกล้หมด (อายุ 1 ชั่วโมง)
// - โหมดทดลอง (NEXT_PUBLIC_ALLOW_DEMO_AUTH=true เฉพาะเครื่องนักพัฒนา): ส่ง X-User-Id แทน · หลังบ้านต้องเปิด ALLOW_DEMO_AUTH ด้วย
//   บนเซิร์ฟเวอร์จริงหลังบ้านปิดโหมดนี้เองเสมอ (config.demo_auth_allowed)
import { auth } from "./firebase";

const DEMO_KEY = "uid";

export function isDemoEnabled(): boolean {
  return process.env.NEXT_PUBLIC_ALLOW_DEMO_AUTH === "true";
}

export function readDemoUid(): string | null {
  if (!isDemoEnabled() || typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(DEMO_KEY)?.trim() || null;
  } catch {
    return null;
  }
}

export function writeDemoUid(uid: string | null): void {
  try {
    if (uid) window.localStorage.setItem(DEMO_KEY, uid.trim());
    else window.localStorage.removeItem(DEMO_KEY);
  } catch {
    /* เบราว์เซอร์ปิด localStorage: ใช้โหมดทดลองไม่ได้ */
  }
}

export async function authHeaders(): Promise<Record<string, string>> {
  const user = auth.currentUser;
  if (user) return { Authorization: `Bearer ${await user.getIdToken()}` };
  const demo = readDemoUid();
  if (demo) return { "X-User-Id": demo };
  return {};
}
