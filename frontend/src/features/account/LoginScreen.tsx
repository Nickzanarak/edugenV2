"use client";
// หน้าเข้าสู่ระบบ / สมัคร (02 §5.11 · แทนป๊อปอัป A1 เดิม ของข้างในคงเดิม)
// ซ้าย: บอก 4 อย่างที่ระบบเก็บให้ · ขวา: การ์ด แท็บ เข้าสู่ระบบ / สมัครสมาชิก · error ภาษาไทย · เสร็จแล้วกลับหน้าที่มา (?next=)
import { createUserWithEmailAndPassword, signInWithEmailAndPassword } from "firebase/auth";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useId, useState, type FormEvent } from "react";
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

// ช่องรหัสผ่าน: กรอบเดียวกับ INPUT แต่ข้างในมีปุ่ม "แสดง/ซ่อน" · วงโฟกัสอยู่ที่กรอบ (focus-within) ไม่ใช่ที่ตัวช่อง
const FIELD =
  "flex items-stretch bg-white border-2 border-line rounded-lg " +
  "focus-within:border-blue focus-within:outline-3 focus-within:outline-blue-tint focus-within:outline-offset-0";
const EYE =
  "flex items-center gap-1.5 my-1 mr-1 px-3 rounded-md font-head font-medium text-sm text-ink2 cursor-pointer " +
  "hover:bg-wash hover:text-ink";

// ลูกเล่นสลับแท็บ (แบบ ก ที่เจ้าของเลือก 2026-12-13):
// 1) ก้อนฟ้าของแท็บที่เลือกเป็นก้อนเดียว เลื่อนไปหาแท็บที่กด (เด้งนิด ๆ ตอนถึง)
// 2) เนื้อในการ์ดเลื่อนเข้ามาตามทิศที่กด: ไปสมัคร = มาจากขวา · กลับเข้าสู่ระบบ = มาจากซ้าย
// 3) ช่องยืนยันรหัสผ่านค่อย ๆ ยืดออก/หดเก็บ ไม่โผล่ทันที
// ผู้ใช้ตั้ง "ลดการเคลื่อนไหว" = สลับทันที (globals.css ท้ายไฟล์)
// แท็บหน้าตาเท่าปุ่มเล็ก (Button size sm) แต่ตัวที่เลือกโปร่งใส ให้ก้อนฟ้าข้างหลังโชว์แทน
const TAB =
  "relative z-10 min-h-11 mb-0.75 px-[.9em] py-[.3em] rounded-md border-2 font-head font-medium text-sm leading-[1.2] cursor-pointer " +
  "border-line shadow-edge-3 shadow-line transition-[border-color,box-shadow,translate] duration-200 " +
  "not-aria-selected:hover:bg-wash not-aria-selected:active:translate-y-0.5 not-aria-selected:active:shadow-edge-1 " +
  "aria-selected:border-transparent aria-selected:shadow-transparent";
const PILL =
  "absolute left-0 top-0 h-[calc(100%-3px)] w-[calc(50%-5px)] rounded-md border-2 border-blue bg-blue-tint shadow-edge-3 shadow-blue " +
  "transition-transform duration-350 ease-[cubic-bezier(.3,1.3,.5,1)]";
const ENTER = { left: "animate-enter-left", right: "animate-enter-right" } as const;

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
  const [enter, setEnter] = useState<keyof typeof ENTER | null>(null); // ทิศที่เนื้อการ์ดเลื่อนเข้ามา (ยังไม่สลับ = ไม่เลื่อน)

  // เข้าสู่ระบบอยู่แล้ว (หรือเพิ่งเข้าสำเร็จ) → กลับหน้าที่มา
  useEffect(() => {
    if (ready && session) router.replace(next);
  }, [ready, session, next, router]);

  const up = mode === "up";

  const switchMode = (m: Mode) => {
    if (m === mode) return;
    setMode(m);
    setEnter(m === "up" ? "right" : "left"); // สลับทีไรชื่อลูกเล่นเปลี่ยนทุกครั้ง เบราว์เซอร์จึงเล่นใหม่เอง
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
    // short: (จอเตี้ย 1280×720) บีบระยะบน + ระยะในการ์ด ให้ปุ่ม "สมัครสมาชิก" อยู่ในจอโดยไม่ต้องเลื่อน
    <main className="wrap max-w-wide grid grid-cols-[1fr_440px] gap-14 items-center pt-14 pb-20 short:pt-4 max-md:grid-cols-1 max-md:gap-7 max-md:pt-7.5">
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
        <form className="grid gap-4 p-7 short:gap-3 short:p-6 bg-white border-[2.5px] border-ink rounded-5xl shadow-edge-7 shadow-ink overflow-hidden" onSubmit={submit} noValidate>
          <div className="relative grid grid-cols-2 gap-2.5" role="tablist" aria-label="เข้าสู่ระบบหรือสมัคร">
            <span aria-hidden="true" className={`${PILL} ${up ? "translate-x-[calc(100%+10px)]" : "translate-x-0"}`} />
            <button type="button" role="tab" aria-selected={!up} className={TAB} onClick={() => switchMode("in")}>เข้าสู่ระบบ</button>
            <button type="button" role="tab" aria-selected={up} className={TAB} onClick={() => switchMode("up")}>สมัครสมาชิก</button>
          </div>

          <div className={`grid gap-4 short:gap-3 ${enter ? ENTER[enter] : ""}`}>
            <h2>{up ? "สร้างบัญชีใหม่" : "ยินดีต้อนรับกลับมา"}</h2>
            <label className={LABEL}>
              อีเมล
              <input className={INPUT} type="email" autoComplete="email" placeholder="name@example.com" value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
            {/* รหัสผ่าน + ช่องยืนยัน อยู่กล่องเดียวกัน: ช่องยืนยันตอนหดสูง 0 จริง ไม่เหลือช่องว่างของ grid ค้าง */}
            <div>
              {/* key ตามแท็บ: สลับแท็บแล้วรหัสกลับเป็นซ่อนเสมอ */}
              <PasswordField
                key={`pw-${mode}`}
                label="รหัสผ่าน"
                value={password}
                onChange={setPassword}
                autoComplete={up ? "new-password" : "current-password"}
                hint={up ? "อย่างน้อย 6 ตัวอักษร" : undefined}
              />
              {/* ช่องยืนยันรหัสผ่าน (แท็บสมัคร): ยืด/หดด้วยความสูงแถว 0fr ↔ 1fr · ตอนหดใช้ inert = กด Tab ข้าม โปรแกรมอ่านจอไม่อ่าน
                  -mx-1.5/px-1.5 เผื่อที่ให้วงโฟกัส ไม่ให้ถูกตัดขอบตอนซ่อนส่วนเกิน */}
              <div className={`grid transition-[grid-template-rows] duration-300 ease-out ${up ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`} inert={!up}>
                <div className="min-h-0 overflow-hidden -mx-1.5">
                  <div className="pt-4 short:pt-3 px-1.5">
                    <PasswordField
                      key={`pw2-${mode}`}
                      label="ยืนยันรหัสผ่าน"
                      value={confirm}
                      onChange={setConfirm}
                      autoComplete="new-password"
                      hint="พิมพ์รหัสผ่านเดิมอีกครั้ง"
                    />
                  </div>
                </div>
              </div>
            </div>
            {error && <ErrorBox>{error}</ErrorBox>}
            <Button type="submit" tone="blue" size="lg" disabled={busy}>
              {busy ? "กำลังตรวจสอบ…" : up ? "สมัครสมาชิก" : "เข้าสู่ระบบ"}
            </Button>
            {/* จอเตี้ย: ซ่อนบรรทัดนี้ (ซ้ำกับแท็บด้านบน) การ์ดทั้งใบจะได้อยู่ในจอ */}
            <p className={`${HINT} short:hidden`}>{up ? 'มีบัญชีแล้ว กด "เข้าสู่ระบบ" ด้านบน' : 'ยังไม่มีบัญชี กด "สมัครสมาชิก" ด้านบน'}</p>
          </div>
        </form>

        {isDemoEnabled() && <DemoLogin onDone={refreshDemo} />}
      </div>
    </main>
  );
}

/**
 * ช่องรหัสผ่าน + ปุ่ม "แสดง/ซ่อน" (เจ้าของขอ 2026-12-13 · ทุกช่องรหัสผ่านทั้ง 2 แท็บ)
 * ปุ่มมีไอคอนตา + คำเสมอ (กฎโปรเจกเตอร์: ไม่ใช้ไอคอนอย่างเดียว) · กดแล้วตัวอักษรโชว์ ไอคอนเปลี่ยนเป็นตามีขีด
 * label แยกจากกรอบ (htmlFor) ไม่ครอบปุ่มไว้ ไม่งั้นชื่อช่องที่โปรแกรมอ่านจออ่านจะมีคำ "แสดง" ติดมาด้วย
 */
function PasswordField({ label, value, onChange, autoComplete, hint }: {
  label: string; value: string; onChange: (v: string) => void; autoComplete: string; hint?: string;
}) {
  const id = useId();
  const [shown, setShown] = useState(false);
  return (
    <div className="grid gap-1.5">
      <label htmlFor={id} className="font-head font-medium">{label}</label>
      <div className={FIELD}>
        <input
          id={id}
          className="flex-1 min-w-0 bg-transparent px-4 py-3 text-md font-body outline-none"
          type={shown ? "text" : "password"}
          autoComplete={autoComplete}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          aria-describedby={hint ? `${id}-hint` : undefined}
        />
        <button type="button" className={EYE} onClick={() => setShown((s) => !s)} aria-controls={id} aria-label={shown ? "ซ่อนรหัสผ่าน" : "แสดงรหัสผ่าน"}>
          <Icon name={shown ? "eyeOff" : "eye"} size={20} />
          {shown ? "ซ่อน" : "แสดง"}
        </button>
      </div>
      {hint && <span className={HINT} id={`${id}-hint`}>{hint}</span>}
    </div>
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
