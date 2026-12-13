"use client";
// แท็บโน้ต (02 §5.9): กระดาษมีเส้น · บันทึกเองเมื่อหยุดพิมพ์ 1.2 วิ
// ใต้กล่อง: "กำลังบันทึก…" → ✓ "บันทึกแล้ว 14:32" · บันทึกไม่ได้ = ! "ยังไม่ได้บันทึก …" + "ลองบันทึกอีกครั้ง" (ข้อความยังอยู่ในกล่อง)
// สภาพ: กำลังโหลด · โหลดไม่สำเร็จ (ไม่เปิดกล่องให้พิมพ์ กันบันทึกโน้ตว่างทับของจริง) · ว่าง (ข้อความจาง) · มีโน้ต
import { useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { errorCode } from "@/shared/api/client";
import { errorText } from "@/shared/api/errors";
import { whenShort } from "@/shared/format";
import { Button } from "@/shared/ui/Button";
import { Icon } from "@/shared/ui/Icon";
import { Skeleton } from "@/shared/ui/Skeleton";
import { ErrorState } from "@/shared/ui/StatusBox";
import { patchCover } from "@/features/documents/api";
import { NOTE_MAX_CHARS, NOTE_SAVE_DELAY, saveNote, useNote, type DocNote } from "./api";

export function NoteScreen() {
  const { docId } = useParams<{ docId: string }>();
  const note = useNote(docId);

  if (note.isPending) {
    return (
      <div aria-busy="true" aria-label="กำลังโหลดโน้ต">
        <Skeleton height={400} className="rounded-4xl" />
      </div>
    );
  }
  if (note.isError) {
    return (
      <ErrorState tag="โหลดโน้ตไม่สำเร็จ" title="เปิดโน้ตไม่ได้ตอนนี้"
        actions={<Button tone="mint" onClick={() => void note.refetch()}><Icon name="retry" />ลองใหม่</Button>}>
        <p>โน้ตของคุณยังอยู่ครบ แค่ดึงมาไม่สำเร็จ · {errorText(note.error)}</p>
      </ErrorState>
    );
  }
  return <NoteEditor key={docId} docId={docId} initial={note.data} />;
}

type Status =
  | { kind: "idle" }                      // ยังไม่เคยบันทึก และยังไม่ได้พิมพ์
  | { kind: "pending" }                   // พิมพ์อยู่ / กำลังส่ง → "กำลังบันทึก…"
  | { kind: "saved"; at: string | null }  // ✓ บันทึกแล้ว
  | { kind: "error"; code: string };      // ! ยังไม่ได้บันทึก

// เหตุที่บันทึกไม่ได้ (ต่อท้าย "ยังไม่ได้บันทึก")
const SAVE_ERROR: Record<string, string> = {
  network: "เชื่อมต่อไม่ได้",
  note_too_long: `โน้ตยาวเกิน ${NOTE_MAX_CHARS.toLocaleString("en-US")} ตัวอักษร ลบบางส่วนแล้วจะบันทึกต่อเอง`,
  not_found: "ไม่พบเอกสารนี้แล้ว",
  unauthorized: "ต้องเข้าสู่ระบบอีกครั้ง",
  save_failed: "ระบบบันทึกไม่สำเร็จ",
  db_unavailable: "ฐานข้อมูลยังไม่พร้อม",
  server: "เซิร์ฟเวอร์ขัดข้อง",
};

/** "บันทึกแล้ว 14:32" (วันนี้) · "บันทึกแล้ว เมื่อวาน" · "บันทึกแล้ว 7 ธ.ค." */
function savedLine(at: string | null): string {
  if (!at) return "บันทึกแล้ว";
  return `บันทึกแล้ว ${whenShort(at).replace(/^วันนี้ /, "")}`;
}

function NoteEditor({ docId, initial }: { docId: string; initial: DocNote }) {
  const qc = useQueryClient();
  const [text, setText] = useState(initial.content);
  const [status, setStatus] = useState<Status>(
    initial.updatedAt ? { kind: "saved", at: initial.updatedAt } : { kind: "idle" },
  );

  // ค่าที่ต้องใช้ข้ามรอบ (ไม่ทำให้หน้าวาดใหม่)
  const latest = useRef(initial.content);  // ข้อความล่าสุดในกล่อง
  const saved = useRef(initial.content);   // ข้อความที่หลังบ้านเก็บแล้ว
  const savedAt = useRef(initial.updatedAt);
  const timer = useRef<number | null>(null);
  const busy = useRef(false);              // มีคำขอบันทึกค้างอยู่ (ส่งทีละคำขอ บันทึกทีหลังชนะ)
  const alive = useRef(true);

  const afterSave = useCallback((content: string) => {
    patchCover(qc, docId, { hasNote: content.trim() !== "", status: "active" });
  }, [qc, docId]);

  // ส่งทีละคำขอ · พิมพ์ต่อระหว่างส่ง: ถ้ายังพิมพ์อยู่ (มีตัวนับเวลา) ให้ตัวนับเรียกใหม่เอง ถ้าหยุดแล้วส่งข้อความล่าสุดต่อเลย
  const save = useCallback(async () => {
    if (timer.current) { window.clearTimeout(timer.current); timer.current = null; }
    if (busy.current) return; // คำขอที่ค้างอยู่จบแล้วจะเช็กว่ามีข้อความใหม่ไหม
    busy.current = true;
    try {
      while (latest.current !== saved.current && !timer.current) {
        const content = latest.current;
        if (content.length > NOTE_MAX_CHARS) {
          if (alive.current) setStatus({ kind: "error", code: "note_too_long" });
          return;
        }
        if (alive.current) setStatus({ kind: "pending" });
        const res = await saveNote(docId, content);
        saved.current = content;
        savedAt.current = res.updatedAt;
        afterSave(content);
        if (alive.current && latest.current === content) setStatus({ kind: "saved", at: res.updatedAt });
      }
    } catch (err) {
      if (alive.current) setStatus({ kind: "error", code: errorCode(err) });
    } finally {
      busy.current = false;
    }
  }, [docId, afterSave]);

  function onChange(value: string) {
    setText(value);
    latest.current = value;
    if (timer.current) window.clearTimeout(timer.current);
    if (value === saved.current && !busy.current) {
      // พิมพ์แล้วลบกลับเป็นเหมือนที่บันทึกไว้ = ไม่ต้องส่ง
      const at = savedAt.current;
      setStatus(at ? { kind: "saved", at } : { kind: "idle" });
      return;
    }
    if (value.length > NOTE_MAX_CHARS) { setStatus({ kind: "error", code: "note_too_long" }); return; }
    setStatus({ kind: "pending" });
    timer.current = window.setTimeout(() => void save(), NOTE_SAVE_DELAY);
  }

  // ออกจากแท็บก่อนครบ 1.2 วิ → ส่งที่ค้างไปเลย · ปิด/รีเฟรชหน้าตอนยังไม่ได้บันทึก → เบราว์เซอร์ถามก่อน
  useEffect(() => {
    alive.current = true;
    const warn = (e: BeforeUnloadEvent) => {
      if (latest.current !== saved.current) e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      alive.current = false;
      window.removeEventListener("beforeunload", warn);
      if (timer.current) window.clearTimeout(timer.current);
      const content = latest.current;
      if (content !== saved.current && !busy.current && content.length <= NOTE_MAX_CHARS) {
        saveNote(docId, content).then(() => afterSave(content), () => {});
      }
    };
  }, [docId, afterSave]);

  return (
    <div
      className={
        "border-[2.5px] border-mint-dk rounded-4xl shadow-edge-6 shadow-mint-dk overflow-hidden bg-white " +
        "focus-within:outline-3 focus-within:outline-blue focus-within:outline-offset-3"
      }
    >
      <label htmlFor="note" className="sr-only">โน้ตของเอกสารนี้</label>
      <textarea
        id="note"
        value={text}
        onChange={(e) => onChange(e.target.value)}
        placeholder="จดสิ่งที่อยากจำไว้กับเอกสารนี้"
        className={
          "block w-full min-h-[340px] border-0 px-6.5 py-5.5 text-lg leading-[2] resize-y bg-white focus-visible:outline-none " +
          "bg-[linear-gradient(transparent_calc(2em-2px),var(--color-mint-tint)_calc(2em-2px))] bg-size-[100%_2em] bg-local bg-position-[0_22px] " +
          "max-sm:px-4.5"
        }
      />
      <div className="flex flex-wrap justify-between items-center gap-x-3 gap-y-1 px-4.5 py-2.5 bg-mint-tint border-t-2 border-mint-dk font-medium">
        <span aria-live="polite" className="inline-flex flex-wrap items-center gap-x-2 gap-y-1">
          <StatusLine status={status} onRetry={() => void save()} />
        </span>
        <span className="text-ink2 text-sm">บันทึกให้อัตโนมัติเมื่อหยุดพิมพ์</span>
      </div>
    </div>
  );
}

function StatusLine({ status, onRetry }: { status: Status; onRetry: () => void }) {
  switch (status.kind) {
    case "idle":
      return null;
    case "pending":
      return <span>กำลังบันทึก…</span>;
    case "saved":
      return (
        <span className="inline-flex items-center gap-1.5">
          <Icon name="check" size={20} className="text-good" />
          {savedLine(status.at)}
        </span>
      );
    case "error":
      return (
        <>
          <span className="inline-flex items-center gap-1.5 text-bad">
            <Icon name="alert" size={20} />
            ยังไม่ได้บันทึก {errorText(status.code, SAVE_ERROR)}
          </span>
          {status.code !== "note_too_long" && <Button size="sm" onClick={onRetry}><Icon name="retry" size={20} />ลองบันทึกอีกครั้ง</Button>}
        </>
      );
  }
}
