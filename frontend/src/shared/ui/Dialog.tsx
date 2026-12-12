"use client";
// ป๊อปอัป (02 §4.4): พื้นหลังมืด กล่องมน · Esc ปิด · โฟกัสวนอยู่ในกล่อง · ปิดแล้วโฟกัสกลับที่ปุ่มที่เปิด
// ปุ่มรองซ้าย ปุ่มหลักขวา (ใส่ใน DialogActions) · ป๊อปอัปลบใช้ role="alertdialog" และปุ่มยืนยันสีแดง
import { useEffect, useId, useRef, type ReactNode } from "react";

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function Dialog({ open, onClose, title, alert = false, busy = false, children }: {
  open: boolean;
  onClose: () => void;
  /** หัวข้อของป๊อปอัป (ผู้อ่านหน้าจออ่านชื่อนี้) */
  title: ReactNode;
  /** ป๊อปอัปยืนยันการลบ: กดพื้นหลังไม่ปิด กันพลาด */
  alert?: boolean;
  /** กำลังส่งคำขอ: Esc / พื้นหลังไม่ปิด */
  busy?: boolean;
  children: ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const closeRef = useRef(onClose);
  const busyRef = useRef(busy);
  useEffect(() => {
    closeRef.current = onClose;
    busyRef.current = busy;
  });

  useEffect(() => {
    if (!open) return;
    const opener = document.activeElement as HTMLElement | null;
    const el = box.current;
    // โฟกัสช่องกรอกตัวแรก ถ้าไม่มีก็ปุ่มแรก
    const first = el?.querySelector<HTMLElement>("input, textarea") ?? el?.querySelector<HTMLElement>(FOCUSABLE);
    first?.focus();

    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busyRef.current) {
        e.stopPropagation();
        closeRef.current();
        return;
      }
      if (e.key !== "Tab" || !el) return;
      const items = [...el.querySelectorAll<HTMLElement>(FOCUSABLE)];
      if (!items.length) return;
      const head = items[0], tail = items[items.length - 1];
      if (e.shiftKey && document.activeElement === head) { e.preventDefault(); tail.focus(); }
      else if (!e.shiftKey && document.activeElement === tail) { e.preventDefault(); head.focus(); }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      opener?.focus?.();
    };
  }, [open]);

  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center p-5 bg-ink/55"
      onMouseDown={(e) => { if (e.target === e.currentTarget && !alert && !busy) onClose(); }}
    >
      <div
        ref={box}
        className="grid gap-4 w-full max-w-[560px] max-h-[calc(100vh-40px)] overflow-auto p-7.5 bg-white border-[2.5px] border-ink rounded-4xl shadow-edge-8 shadow-ink animate-pop"
        role={alert ? "alertdialog" : "dialog"} aria-modal="true" aria-labelledby={titleId}
      >
        <h2 id={titleId} className="text-[1.4rem]">{title}</h2>
        {children}
      </div>
    </div>
  );
}

/** แถวปุ่มท้ายป๊อปอัป: ปุ่มรองซ้าย ปุ่มหลักขวา ชิดขวา */
export function DialogActions({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap justify-end gap-3 mt-1.5">{children}</div>;
}
