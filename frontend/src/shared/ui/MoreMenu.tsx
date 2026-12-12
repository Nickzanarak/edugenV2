"use client";
// เมนู ••• (02 §4.1 ของที่ไม่ได้ใช้บ่อย) · ปุ่มเห็นตลอด ไม่โผล่ตอนเอาเมาส์ชี้ (กฎโปรเจกเตอร์ S4)
// เปิดแล้วโฟกัสรายการแรก · ลูกศรขึ้นลงเลื่อน · Esc / กดข้างนอก = ปิด
import { useEffect, useRef, useState } from "react";
import { btnClass } from "./Button";
import { Icon, type IconName } from "./Icon";

export type MenuItem = { label: string; icon: IconName; onSelect: () => void; danger?: boolean };

export function MoreMenu({ label, items }: { label: string; items: MenuItem[] }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const list = () => [...(wrap.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? [])];
    list()[0]?.focus();
    const onDown = (e: MouseEvent) => { if (!wrap.current?.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { setOpen(false); btn.current?.focus(); return; }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const items = list();
        const at = items.indexOf(document.activeElement as HTMLButtonElement);
        const next = e.key === "ArrowDown" ? (at + 1) % items.length : (at - 1 + items.length) % items.length;
        items[next]?.focus();
      }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className="relative" ref={wrap}>
      <button
        ref={btn}
        type="button"
        className={btnClass({ size: "sm", icon: true })}
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <Icon name="more" />
      </button>
      {open && (
        <div
          className="absolute right-0 top-[calc(100%+2px)] z-30 grid min-w-50 p-1.5 bg-white border-2 border-ink rounded-xl shadow-edge-5 shadow-ink animate-pop-fast"
          role="menu" aria-label={label}
        >
          {items.map((it) => (
            <button
              key={it.label}
              type="button"
              role="menuitem"
              className={
                "flex gap-2.5 items-center text-left px-3 py-2.5 rounded-sm font-medium cursor-pointer hover:bg-wash focus-visible:bg-wash" +
                (it.danger ? " text-bad" : "")
              }
              // คืนโฟกัสให้ปุ่ม ••• ก่อน: ป๊อปอัปที่เปิดต่อจะจำปุ่มนี้ไว้คืนโฟกัสตอนปิด (ตัวเลือกในเมนูหายไปแล้ว)
              onClick={() => { setOpen(false); btn.current?.focus(); it.onSelect(); }}
            >
              <Icon name={it.icon} />{it.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
