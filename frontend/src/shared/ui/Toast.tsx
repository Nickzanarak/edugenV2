"use client";
// ข้อความลอย (02 §4.4): กล่องดำล่างกลาง หายใน 2.6 วินาที · ใช้บอกผลของปุ่ม ("เก็บลงชุดแล้ว")
// มีไอคอน + คำเสมอ · error ห้ามบอกด้วย toast อย่างเดียว ต้องมีข้อความในส่วนที่พังด้วย
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "./Icon";

type Kind = "done" | "info";
type Item = { id: number; message: string; kind: Kind };
type Ctx = { showToast: (message: string, kind?: Kind) => void };

const ToastContext = createContext<Ctx>({ showToast: () => {} });

export function useToast(): Ctx {
  return useContext(ToastContext);
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [item, setItem] = useState<Item | null>(null);
  const timer = useRef<number | null>(null);

  const showToast = useCallback((message: string, kind: Kind = "done") => {
    if (timer.current) window.clearTimeout(timer.current);
    setItem({ id: Date.now(), message, kind });
    timer.current = window.setTimeout(() => setItem(null), 2600);
  }, []);

  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current); }, []);

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <div aria-live="polite" role="status">
        {item && (
          <div
            key={item.id}
            className="fixed left-1/2 bottom-7 z-70 -translate-x-1/2 flex items-center gap-2.5 max-w-[calc(100vw-40px)] px-5.5 py-3 rounded-lg bg-ink text-white font-medium animate-toast-in"
          >
            {item.kind === "done" && <Icon name="check" />}
            {item.message}
          </div>
        )}
      </div>
    </ToastContext.Provider>
  );
}
