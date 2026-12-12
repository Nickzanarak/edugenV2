// แปลรหัส error ของ Firebase Auth เป็นไทย (ชุดเดียวกับป๊อปอัปเข้าสู่ระบบเดิม AuthModal.tsx)
const MESSAGES: Record<string, string> = {
  "auth/email-already-in-use": "อีเมลนี้ถูกใช้สมัครไปแล้ว ลองเข้าสู่ระบบแทน",
  "auth/invalid-email": "รูปแบบอีเมลไม่ถูกต้อง",
  "auth/weak-password": "รหัสผ่านสั้นเกินไป ต้องมีอย่างน้อย 6 ตัวอักษร",
  "auth/wrong-password": "อีเมลหรือรหัสผ่านไม่ถูกต้อง",
  "auth/user-not-found": "ไม่พบบัญชีนี้ ลองสมัครสมาชิกก่อน",
  "auth/invalid-credential": "อีเมลหรือรหัสผ่านไม่ถูกต้อง",
  "auth/too-many-requests": "ลองผิดหลายครั้งเกินไป รอสักครู่แล้วลองใหม่",
  "auth/network-request-failed": "เชื่อมต่อไม่ได้ ตรวจสอบอินเทอร์เน็ตแล้วลองใหม่",
  "auth/operation-not-allowed": "ระบบยังไม่เปิดให้สมัครด้วยอีเมล ติดต่อผู้ดูแล",
};

export function authErrorText(err: unknown): string {
  const code = (err as { code?: string } | null)?.code ?? "";
  return MESSAGES[code] ?? "เข้าสู่ระบบไม่สำเร็จ ลองอีกครั้ง";
}
