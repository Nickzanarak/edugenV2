"use client";
// สถานะล็อกอินของทั้งเว็บ
// - ฟัง onIdTokenChanged (ไม่ใช่ onAuthStateChanged) เพราะบัตรหมดอายุทุก 1 ชั่วโมงและถูกต่ออายุเอง
// - ขอบัตรใหม่ทุก 50 นาที เผื่อเปิดหน้าทิ้งไว้นาน (A6 · ทำแบบหน้าเว็บเดิม)
// - ได้ 401 จาก API → ป๊อปอัป "เข้าสู่ระบบก่อนนะ" (A2)
// - เปลี่ยนผู้ใช้ / ออกจากระบบ → ล้างข้อมูลที่จำไว้ทั้งหมด กันเห็นเอกสารของคนก่อน
import { useQueryClient } from "@tanstack/react-query";
import { onIdTokenChanged, signOut as fbSignOut } from "firebase/auth";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { setUnauthorizedHandler } from "../api/client";
import { ButtonLink, Button } from "../ui/Button";
import { Dialog, DialogActions } from "../ui/Dialog";
import { auth } from "./firebase";
import { readDemoUid, writeDemoUid } from "./session";

export type Session = { uid: string; email: string | null; demo: boolean };
type Reason = "create" | "expired";

type AuthCtx = {
  session: Session | null;
  /** รู้ผลล็อกอินแล้ว (ก่อนหน้านี้ยังไม่รู้ว่าล็อกอินอยู่ไหม อย่าเพิ่งพาไปหน้าเข้าสู่ระบบ) */
  ready: boolean;
  signOut: () => Promise<void>;
  /** เปิดป๊อปอัป "เข้าสู่ระบบก่อนนะ" */
  askLogin: (reason?: Reason) => void;
  /** โหมดทดลอง: อ่าน uid จากเครื่องใหม่หลังตั้งค่า */
  refreshDemo: () => void;
  /** กำลังออกจากระบบจากหน้านี้ (กำลังพากลับหน้าแรก) → ตัวกันหน้าไม่ต้องพาไปหน้าเข้าสู่ระบบ */
  isLeaving: (path: string) => boolean;
};

const AuthContext = createContext<AuthCtx | null>(null);

export function useAuth(): AuthCtx {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth ต้องอยู่ใต้ AuthProvider");
  return ctx;
}

function demoSession(): Session | null {
  const uid = readDemoUid();
  return uid ? { uid, email: null, demo: true } : null;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [ready, setReady] = useState(false);
  const [asking, setAsking] = useState<Reason | null>(null);
  const qc = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const lastUid = useRef<string | null>(null);
  const sessionRef = useRef<Session | null>(null);
  const leavingFrom = useRef<string | null>(null);

  const apply = useCallback((next: Session | null) => {
    if ((next?.uid ?? null) !== lastUid.current) qc.clear();
    lastUid.current = next?.uid ?? null;
    sessionRef.current = next;
    setSession(next);
  }, [qc]);

  useEffect(() => {
    const unsub = onIdTokenChanged(auth, (user) => {
      apply(user ? { uid: user.uid, email: user.email, demo: false } : demoSession());
      setReady(true);
    });
    const timer = window.setInterval(() => {
      auth.currentUser?.getIdToken(true).catch(() => { /* รอบหน้าลองใหม่ */ });
    }, 50 * 60 * 1000);
    return () => { unsub(); window.clearInterval(timer); };
  }, [apply]);

  useEffect(() => {
    setUnauthorizedHandler(() => setAsking(sessionRef.current ? "expired" : "create"));
    return () => setUnauthorizedHandler(null);
  }, []);

  // ออกจากระบบแล้วกลับหน้าแรก (A3) · จำหน้าที่ออกไว้ ไม่งั้นตัวกันหน้า (RequireAuth) เห็นว่าไม่มีผู้ใช้
  // แล้วพาไปหน้าเข้าสู่ระบบก่อนที่การพากลับหน้าแรกจะเสร็จ · ย้ายหน้าเมื่อไหร่ก็ล้างค่า
  useEffect(() => {
    if (leavingFrom.current && pathname !== leavingFrom.current) leavingFrom.current = null;
  }, [pathname]);

  const signOut = useCallback(async () => {
    leavingFrom.current = pathname;
    router.push("/");
    if (auth.currentUser) await fbSignOut(auth).catch(() => {});
    writeDemoUid(null);
    apply(null);
  }, [apply, router, pathname]);

  const isLeaving = useCallback((path: string) => leavingFrom.current === path, []);

  const refreshDemo = useCallback(() => {
    if (!auth.currentUser) apply(demoSession());
  }, [apply]);

  const askLogin = useCallback((reason: Reason = "create") => setAsking(reason), []);

  return (
    <AuthContext.Provider value={{ session, ready, signOut, askLogin, refreshDemo, isLeaving }}>
      {children}
      <Dialog open={asking !== null} onClose={() => setAsking(null)} title={asking === "expired" ? "เข้าสู่ระบบอีกครั้งนะ" : "เข้าสู่ระบบก่อนนะ"}>
        <p>
          {asking === "expired"
            ? "การเข้าสู่ระบบหมดอายุแล้ว เข้าสู่ระบบอีกครั้งเพื่อทำต่อ งานที่บันทึกไว้ยังอยู่ครบ"
            : "การสร้างเอกสารต้องมีบัญชี ระบบจะได้เก็บเอกสาร สรุป ข้อสอบ และโน้ตไว้ให้คุณกลับมาดูได้"}
        </p>
        <DialogActions>
          <Button onClick={() => setAsking(null)}>ไว้ก่อน</Button>
          <ButtonLink
            tone="blue"
            href={`/login?next=${encodeURIComponent(pathname || "/")}`}
            onClick={() => setAsking(null)}
          >
            เข้าสู่ระบบ
          </ButtonLink>
        </DialogActions>
      </Dialog>
    </AuthContext.Provider>
  );
}
