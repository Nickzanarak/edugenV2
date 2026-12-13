"use client";
// หน้าเข้าสู่ระบบ / สมัคร (02 §5.11 · แทนป๊อปอัป A1 เดิม ของข้างในคงเดิม)
// ซ้าย: บอก 4 อย่างที่ระบบเก็บให้ · ขวา: การ์ด แท็บ เข้าสู่ระบบ / สมัครสมาชิก · error ภาษาไทย · เสร็จแล้วกลับหน้าที่มา (?next=)
import { createUserWithEmailAndPassword, signInWithEmailAndPassword } from "firebase/auth";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { useAuth } from "@/shared/auth/AuthProvider";
import { auth } from "@/shared/auth/firebase";
import { isDemoEnabled, writeDemoUid } from "@/shared/auth/session";
import { Button } from "@/shared/ui/Button";
import { Icon, type IconName } from "@/shared/ui/Icon";
import { ErrorBox, FieldError } from "@/shared/ui/Notice";
import { useToast } from "@/shared/ui/Toast";
import { authErrorText } from "./authErrors";

type Mode = "in" | "up";

// สีของไอคอนตามเครื่องมือ (พื้นสด + ขอบเข้ม)
const PERKS: { icon: IconName; tone: string; text: string }[] = [
  { icon: "sum", tone: "bg-sun border-sun-dk", text: "สรุปพร้อมเลขหน้า เก็บไว้ดูได้ตลอด" },
  { icon: "quiz", tone: "bg-pink border-pink-dk", text: "ข้อสอบและคะแนนทุกครั้งที่ส่ง" },
  { icon: "qa", tone: "bg-sky border-sky-dk", text: "ถาม-ตอบต่อจากครั้งก่อนได้" },
  { icon: "note", tone: "bg-mint border-mint-dk", text: "โน้ตผูกกับเอกสารแต่ละชิ้น" },
];

// ช่องกรอกในการ์ด: พื้นขาว (Tailwind ตั้งช่องกรอกเป็นโปร่งใส ต้องใส่เอง) · โฟกัสแล้วขอบน้ำเงิน + วงฟ้าอ่อน
const INPUT =
  "bg-white border-2 border-line rounded-lg px-4 py-3 text-md font-body font-normal " +
  "focus:border-blue focus:outline-3 focus:outline-blue-tint focus:outline-offset-0";
const LABEL = "grid gap-1.5 font-head font-medium";
const HINT = "font-body font-normal text-sm text-ink2";

/** ที่อยู่ที่จะพากลับไป ต้องเป็นหน้าในเว็บนี้เท่านั้น (กันลิงก์พาออกนอกเว็บ) */
function safeNext(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/login")) return "/";
  return raw;
}

export function LoginScreen() {
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const router = useRouter();
  const { session, ready, refreshDemo } = useAuth();
  const { showToast } = useToast();

  const [mode, setMode] = useState<Mode>("in");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState(""); // ยืนยันรหัสผ่าน (แท็บสมัครเท่านั้น)
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // เข้าสู่ระบบอยู่แล้ว (หรือเพิ่งเข้าสำเร็จ) → กลับหน้าที่มา
  useEffect(() => {
    if (ready && session) router.replace(next);
  }, [ready, session, next, router]);

  const up = mode === "up";

  const switchMode = (m: Mode) => {
    setMode(m);
    setConfirm("");
    setError(null);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const em = email.trim();
    if (!em || !password) return setError("กรอกอีเมลและรหัสผ่าน");
    if (!em.includes("@")) return setError("กรอกอีเมลให้ถูกรูปแบบ");
    if (up && password.length < 6) return setError("รหัสผ่านต้องมีอย่างน้อย 6 ตัวอักษร");
    // สมัคร: รหัสผ่าน 2 ช่องต้องตรงกันทุกตัว ถึงจะส่งไปสร้างบัญชี (เจ้าของขอ 2026-12-12)
    if (up && !confirm) return setError("กรอกรหัสผ่านอีกครั้งในช่องยืนยันรหัสผ่าน");
    if (up && confirm !== password) return setError("รหัสผ่านกับยืนยันรหัสผ่านไม่ตรงกัน");
    setError(null);
    setBusy(true);
    try {
      if (up) await createUserWithEmailAndPassword(auth, em, password);
      else await signInWithEmailAndPassword(auth, em, password);
      showToast(up ? "สมัครสมาชิกแล้ว" : "เข้าสู่ระบบแล้ว");
      // พากลับหน้าเดิมใน useEffect ด้านบน เมื่อสถานะล็อกอินมาถึง
    } catch (err) {
      setError(authErrorText(err));
      setBusy(false);
    }
  };

  return (
    <main className="wrap max-w-wide grid grid-cols-[1fr_440px] gap-14 items-center pt-14 pb-20 max-md:grid-cols-1 max-md:gap-7 max-md:pt-7.5">
      <section>
        <h1 className="text-[2.4rem] leading-[1.3] max-w-[14ch] max-md:text-[2rem]">เก็บชีท สรุป และข้อสอบไว้ที่เดียว</h1>
        <p className="mt-3.5 text-ink2 max-w-[40ch] text-[1.08rem]">เข้าสู่ระบบเพื่ออัปโหลดเอกสาร ระบบจะเก็บทุกอย่างไว้ให้ กลับมาทำต่อได้ทุกเมื่อ</p>
        <ul className="mt-5.5 grid gap-2.5 max-md:hidden">
          {PERKS.map((p) => (
            <li key={p.icon} className="grid grid-cols-[36px_1fr] gap-3 items-center font-medium">
              <span className={`size-8.5 rounded-sm grid place-items-center border-2 ${p.tone}`}>
                <Icon name={p.icon} size={20} />
              </span>
              {p.text}
            </li>
          ))}
        </ul>
      </section>

      <div className="grid gap-5">
        <form className="grid gap-4 p-7 bg-white border-[2.5px] border-ink rounded-5xl shadow-edge-7 shadow-ink" onSubmit={submit} noValidate>
          <div className="grid grid-cols-2 gap-2.5" role="tablist" aria-label="เข้าสู่ระบบหรือสมัคร">
            <Button size="sm" role="tab" aria-selected={!up} onClick={() => switchMode("in")}>เข้าสู่ระบบ</Button>
            <Button size="sm" role="tab" aria-selected={up} onClick={() => switchMode("up")}>สมัครสมาชิก</Button>
          </div>
          <h2>{up ? "สร้างบัญชีใหม่" : "ยินดีต้อนรับกลับมา"}</h2>
          <label className={LABEL}>
            อีเมล
            <input className={INPUT} type="email" autoComplete="email" placeholder="name@example.com" value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className={LABEL}>
            รหัสผ่าน
            <input
              className={INPUT}
              type="password"
              autoComplete={up ? "new-password" : "current-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-describedby={up ? "pw-hint" : undefined}
            />
            {up && <span className={HINT} id="pw-hint">อย่างน้อย 6 ตัวอักษร</span>}
          </label>
          {up && (
            <label className={LABEL}>
              ยืนยันรหัสผ่าน
              <input
                className={INPUT}
                type="password"
                autoComplete="new-password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                aria-describedby="pw2-hint"
              />
              <span className={HINT} id="pw2-hint">พิมพ์รหัสผ่านเดิมอีกครั้ง</span>
            </label>
          )}
          {error && <ErrorBox>{error}</ErrorBox>}
          <Button type="submit" tone="blue" size="lg" disabled={busy}>
            {busy ? "กำลังตรวจสอบ…" : up ? "สมัครสมาชิก" : "เข้าสู่ระบบ"}
          </Button>
          <p className={HINT}>{up ? 'มีบัญชีแล้ว กด "เข้าสู่ระบบ" ด้านบน' : 'ยังไม่มีบัญชี กด "สมัครสมาชิก" ด้านบน'}</p>
        </form>

        {isDemoEnabled() && <DemoLogin onDone={refreshDemo} />}
      </div>
    </main>
  );
}

/**
 * เข้าแบบทดลอง: โผล่เฉพาะเครื่องนักพัฒนาที่ตั้ง NEXT_PUBLIC_ALLOW_DEMO_AUTH=true (เซิร์ฟเวอร์จริงไม่มี)
 * ใช้ได้เฉพาะ uid ที่ขึ้นต้น test- กันเผลอเปิดข้อมูลบัญชีจริง
 */
function DemoLogin({ onDone }: { onDone: () => void }) {
  const [uid, setUid] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const go = () => {
    const v = uid.trim();
    if (!v.startsWith("test-")) return setErr("ใช้ได้เฉพาะ uid ที่ขึ้นต้น test-");
    writeDemoUid(v);
    onDone();
  };
  return (
    <section className="grid gap-2.5 p-4 bg-wash border-2 border-dashed border-line rounded-2xl" aria-label="เข้าแบบทดลอง">
      <b className="font-head font-medium">โหมดทดลองของนักพัฒนา</b>
      <p className={HINT}>มีเฉพาะเครื่องที่เปิดโหมดทดลอง เซิร์ฟเวอร์จริงไม่มีกล่องนี้</p>
      <div className="flex flex-wrap gap-2.5 items-center">
        <label className="sr-only" htmlFor="demo-uid">uid ทดลอง</label>
        <input id="demo-uid" className="flex-1 min-w-45 bg-white border-2 border-line rounded-md px-3 py-2 text-base" value={uid} placeholder="เช่น test-redesign-g" onChange={(e) => setUid(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") go(); }} />
        <Button size="sm" onClick={go}>เข้าแบบทดลอง</Button>
      </div>
      {err && <FieldError>{err}</FieldError>}
    </section>
  );
}
