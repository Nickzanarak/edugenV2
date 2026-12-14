"use client";
// คลังข้อสอบ /bank (02 §5.10)
// - ฟอร์มสร้างชุด (ชื่อ + "สร้างชุด" · Enter ได้)
// - ชุดละแถว: ชื่อ (กดเข้าไปหน้าชุด) · "12 ข้อ จาก 2 เอกสาร และเพิ่มเอง 1 ข้อ" · แก้ล่าสุด · "ส่งออก PDF" · เมนู ••• (เปลี่ยนชื่อชุด · ลบชุด)
// - ลบชุด: ป๊อปอัปบอกว่าข้อในชุดหายด้วย (B3) · ส่งออก: ป๊อปอัปเลือกมี/ไม่มีเฉลย + ชื่อไฟล์ (ExportDialog)
// - สภาพ: กำลังโหลด (แถวเทา) · พัง + ลองใหม่ (ไม่โชว์ "ว่าง" ตอนพัง) · ว่าง · ปกติ
// - เรียงชุดที่สร้างล่าสุดไว้บน (หลังบ้านส่งมาเก่า → ใหม่) สร้างแล้วเห็นชุดใหม่ใต้ฟอร์มทันที
import { useMutation, useQueryClient, type QueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { errorCode } from "@/shared/api/client";
import { errorText } from "@/shared/api/errors";
import { whenShort } from "@/shared/format";
import { Button } from "@/shared/ui/Button";
import { Dialog, DialogActions } from "@/shared/ui/Dialog";
import { Icon } from "@/shared/ui/Icon";
import { MoreMenu } from "@/shared/ui/MoreMenu";
import { ErrorBox, FieldError, NoteBox } from "@/shared/ui/Notice";
import { Skeleton } from "@/shared/ui/Skeleton";
import { EmptyState, ErrorState } from "@/shared/ui/StatusBox";
import { useToast } from "@/shared/ui/Toast";
import { bankKeys, countLine, createSet, deleteSet, renameSet, SET_TITLE_MAX, useSets, type BankSet, type SetDetail } from "./api";
import { ExportDialog, type ExportTarget } from "./ExportDialog";

const TITLE_ERROR: Record<string, string> = {
  title_empty: "ชื่อชุดว่างไม่ได้",
  title_too_long: `ชื่อชุดยาวเกิน ${SET_TITLE_MAX} ตัวอักษร`,
  set_not_found: "ไม่พบชุดนี้แล้ว อาจถูกลบไป",
  network: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ตรวจสอบอินเทอร์เน็ตแล้วกดใหม่",
  server: "เซิร์ฟเวอร์ขัดข้อง กดใหม่อีกครั้ง",
};

// แถวชุด: ชื่อ (กว้างสุด) · แก้ล่าสุด · ส่งออก · ••• · จอแคบซ่อนวันที่
const ROW =
  "relative grid grid-cols-[1fr_auto_auto_52px] gap-4 items-center px-1.5 py-3 border-b-2 border-soft hover:bg-wash " +
  "max-md:grid-cols-[1fr_auto_52px] max-sm:gap-2.5";

/** แก้ชุดในที่จำของรายการ (เปลี่ยนชื่อ / ลบ / เพิ่ม) โดยไม่ต้องโหลดใหม่ */
function patchSets(qc: QueryClient, fn: (items: BankSet[]) => BankSet[]): void {
  qc.setQueryData<{ items: BankSet[] }>(bankKeys.sets, (d) => (d ? { items: fn(d.items) } : d));
}

const newestFirst = (a: BankSet, b: BankSet) => (b.createdAt ?? "").localeCompare(a.createdAt ?? "");

export function BankScreen() {
  const sets = useSets();
  const [exporting, setExporting] = useState<ExportTarget | null>(null);
  const [deleting, setDeleting] = useState<BankSet | null>(null);
  const [fresh, setFresh] = useState<string | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  const items = [...(sets.data?.items ?? [])].sort(newestFirst);

  let body: React.ReactNode;
  if (sets.isPending) {
    body = (
      <div aria-busy="true" aria-label="กำลังโหลดชุดข้อสอบ">
        {[0, 1, 2].map((i) => <Skeleton key={i} height={76} className="mb-2.5" />)}
      </div>
    );
  } else if (sets.isError && !sets.data) {
    body = (
      <ErrorState tag="โหลดคลังข้อสอบไม่สำเร็จ" title="ดึงรายการชุดข้อสอบไม่ได้ตอนนี้"
        actions={<Button tone="blue" onClick={() => void sets.refetch()}><Icon name="retry" />ลองใหม่</Button>}>
        <p>ข้อสอบในคลังยังอยู่ครบ แค่ดึงรายการไม่สำเร็จ · {errorText(sets.error)}</p>
      </ErrorState>
    );
  } else if (!items.length) {
    body = (
      <EmptyState tint="plain" icon="save" title="ยังไม่มีชุดข้อสอบ">
        <p>ตั้งชื่อชุดแรกในกล่องด้านบน แล้วกด “เก็บลงคลัง” ใต้ข้อสอบที่ชอบในหน้าข้อสอบของเอกสาร</p>
      </EmptyState>
    );
  } else {
    body = (
      <ul className="border-t-2 border-soft">
        {items.map((s) => (
          <SetRow key={s.setId} set={s} fresh={s.setId === fresh}
            onExport={() => setExporting({ setId: s.setId, title: s.title })}
            onDelete={() => setDeleting(s)} />
        ))}
      </ul>
    );
  }

  return (
    <main className="pt-5.5 pb-30">
      <div className="wrap max-w-wide grid gap-5.5">
        <div>
          <h1 ref={heading} tabIndex={-1}>คลังข้อสอบ</h1>
          <p className="mt-1 text-ink2">เก็บข้อสอบที่ชอบไว้เป็นชุด แก้ไขได้ เพิ่มข้อเองได้ และส่งออกเป็น PDF</p>
        </div>
        <NewSetForm onCreated={setFresh} disabled={!sets.data} />
        <div>{body}</div>
      </div>
      <ExportDialog target={exporting} onClose={() => setExporting(null)} />
      <DeleteSetDialog set={deleting} onClose={() => setDeleting(null)}
        onDeleted={() => window.setTimeout(() => heading.current?.focus(), 0)} />
    </main>
  );
}

/** ฟอร์มสร้างชุด · ว่าง = บอกให้ตั้งชื่อก่อน (หลังบ้านตั้ง "แบบทดสอบ" ให้เองได้ แต่ชื่อซ้ำกันหลายชุดจะแยกไม่ออก) */
function NewSetForm({ onCreated, disabled }: { onCreated: (setId: string) => void; disabled: boolean }) {
  const qc = useQueryClient();
  const { showToast } = useToast();
  const [title, setTitle] = useState("");
  const [empty, setEmpty] = useState(false);

  const create = useMutation({
    mutationFn: (t: string) => createSet(t),
    onSuccess: (made) => {
      patchSets(qc, (items) => [...items, made]);
      setTitle("");
      onCreated(made.setId);
      showToast(`สร้างชุด “${made.title}” แล้ว`);
    },
  });

  return (
    <form
      className="flex flex-wrap gap-3 items-end px-5.5 py-5 rounded-3xl bg-blue-tint border-2 border-blue"
      onSubmit={(e) => {
        e.preventDefault();
        const t = title.trim();
        if (!t) { setEmpty(true); return; }
        create.mutate(t);
      }}
    >
      <div className="grid gap-1.5 flex-1 min-w-[min(260px,100%)]">
        <label htmlFor="new-set" className="font-head font-medium">ชุดใหม่</label>
        <input
          id="new-set"
          value={title}
          maxLength={SET_TITLE_MAX}
          placeholder="เช่น ทบทวนก่อนสอบกลางภาค"
          onChange={(e) => { setTitle(e.target.value); setEmpty(false); create.reset(); }}
          aria-invalid={empty || undefined}
          className={`w-full min-h-13 px-4 py-2 bg-white border-2 rounded-lg text-md ${empty ? "border-bad" : "border-line"}`}
        />
      </div>
      <Button tone="blue" type="submit" disabled={disabled || create.isPending}>
        <Icon name="plus" />{create.isPending ? "กำลังสร้าง…" : "สร้างชุด"}
      </Button>
      {(empty || create.isError) && (
        <FieldError className="basis-full">
          {empty ? "ตั้งชื่อชุดก่อน แล้วกดสร้างชุด" : `สร้างชุดไม่สำเร็จ · ${errorText(create.error, TITLE_ERROR)}`}
        </FieldError>
      )}
    </form>
  );
}

/** ปกชุด: กระดาษ 3 แผ่นซ้อนกัน (ชมพู เหลือง ขาว) */
function StackBadge() {
  return (
    <span className="relative size-13 flex-none" aria-hidden="true">
      <span className="absolute left-2.5 top-0 w-10 h-11 rounded-[9px] border-2 border-ink bg-pink" />
      <span className="absolute left-1.25 top-1 w-10 h-11 rounded-[9px] border-2 border-ink bg-sun" />
      <span className="absolute left-0 top-2 w-10 h-11 rounded-[9px] border-2 border-ink bg-white" />
    </span>
  );
}

function SetRow({ set, fresh, onExport, onDelete }: {
  set: BankSet; fresh: boolean; onExport: () => void; onDelete: () => void;
}) {
  const [renaming, setRenaming] = useState(false);
  const link = useRef<HTMLAnchorElement>(null);
  const endRename = () => {
    setRenaming(false);
    window.setTimeout(() => link.current?.focus(), 0);
  };
  return (
    <li className={fresh ? `${ROW} animate-rise` : ROW}>
      {renaming ? (
        <RenameBox set={set} onDone={endRename} />
      ) : (
        <Link ref={link} href={`/bank/${set.setId}`} className="group grid grid-cols-[52px_1fr] gap-4 items-center py-1 rounded-sm min-w-0">
          <StackBadge />
          <span>
            <b className="block font-head font-medium text-[1.12rem] [overflow-wrap:anywhere] group-hover:underline underline-offset-4">{set.title}</b>
            <small className="text-ink2 text-sm">{countLine(set)}</small>
          </span>
        </Link>
      )}
      <span className="text-sm font-medium text-right max-md:hidden">
        {set.updatedAt && <>แก้ล่าสุด {whenShort(set.updatedAt)}</>}
      </span>
      <Button size="sm" onClick={onExport} disabled={set.questionCount === 0}
        aria-label={`ส่งออก PDF ชุด ${set.title}`}>
        <Icon name="file" size={20} /><span className="max-sm:sr-only">ส่งออก PDF</span>
      </Button>
      <MoreMenu
        label={`จัดการชุด ${set.title}`}
        items={[
          { label: "เปลี่ยนชื่อชุด", icon: "pen", onSelect: () => setRenaming(true) },
          { label: "ลบชุด", icon: "trash", onSelect: onDelete, danger: true },
        ]}
      />
    </li>
  );
}

/** เปลี่ยนชื่อในแถว (แบบเดียวกับเอกสารของฉัน): Enter บันทึก · Esc ยกเลิก */
function RenameBox({ set, onDone }: { set: BankSet; onDone: () => void }) {
  const qc = useQueryClient();
  const { showToast } = useToast();
  const [name, setName] = useState(set.title);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => { input.current?.focus(); input.current?.select(); }, []);

  const save = useMutation({
    mutationFn: (title: string) => renameSet(set.setId, title),
    onSuccess: (r) => {
      patchSets(qc, (items) => items.map((x) => (x.setId === r.setId ? { ...x, title: r.title, updatedAt: r.updatedAt } : x)));
      qc.setQueryData<SetDetail>(bankKeys.one(r.setId), (d) => (d ? { ...d, set: { ...d.set, title: r.title } } : d));
      showToast("เปลี่ยนชื่อชุดแล้ว");
      onDone();
    },
    onError: (e) => {
      if (errorCode(e) === "set_not_found") void qc.invalidateQueries({ queryKey: bankKeys.sets });
    },
  });

  const submit = () => {
    const v = name.trim();
    if (v === set.title) return onDone();
    save.mutate(v);
  };
  const localErr = !name.trim() ? TITLE_ERROR.title_empty : name.trim().length > SET_TITLE_MAX ? TITLE_ERROR.title_too_long : null;
  const err = save.isError ? errorText(save.error, TITLE_ERROR) : null;

  return (
    <div className="grid grid-cols-[52px_1fr] gap-4 items-center">
      <StackBadge />
      <div className="grid gap-1.5">
        <div className="flex flex-wrap gap-2 items-center">
          <label className="sr-only" htmlFor={`rn-${set.setId}`}>ชื่อชุดใหม่</label>
          <input
            id={`rn-${set.setId}`}
            ref={input}
            className="flex-1 min-w-[min(300px,100%)] bg-white px-3 py-1.5 border-2 border-blue rounded-md font-head text-md"
            value={name}
            maxLength={SET_TITLE_MAX + 20}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !localErr) submit();
              if (e.key === "Escape") onDone();
            }}
            disabled={save.isPending}
          />
          <Button size="sm" tone="blue" onClick={submit} disabled={!!localErr || save.isPending}>
            {save.isPending ? "กำลังบันทึก…" : "บันทึก"}
          </Button>
          <Button size="sm" onClick={onDone} disabled={save.isPending}>ยกเลิก</Button>
        </div>
        {(localErr || err) && <FieldError>{localErr ?? `เปลี่ยนชื่อไม่สำเร็จ · ${err}`}</FieldError>}
      </div>
    </div>
  );
}

/** ป๊อปอัปลบชุด: ข้อในชุดหายด้วย (B3) · ปุ่มแดง "ลบชุดและข้อสอบในชุด" */
function DeleteSetDialog({ set, onClose, onDeleted }: { set: BankSet | null; onClose: () => void; onDeleted: () => void }) {
  const qc = useQueryClient();
  const { showToast } = useToast();
  const del = useMutation({
    // ชุดถูกลบไปแล้ว (เช่น ลบจากอีกแท็บ) = ถือว่าลบสำเร็จ เอาแถวออก
    mutationFn: async (s: BankSet) => {
      try {
        await deleteSet(s.setId);
      } catch (e) {
        if (errorCode(e) !== "set_not_found") throw e;
      }
    },
    onSuccess: (_r, s) => {
      patchSets(qc, (items) => items.filter((x) => x.setId !== s.setId));
      qc.removeQueries({ queryKey: bankKeys.one(s.setId) });
      showToast("ลบชุดแล้ว");
      onClose();
      onDeleted();
    },
  });
  const close = () => { if (!del.isPending) { del.reset(); onClose(); } };
  const n = set?.questionCount ?? 0;

  return (
    <Dialog open={!!set} onClose={close} alert busy={del.isPending} title={<>ลบชุด “{set?.title}” ใช่ไหม</>}>
      <p>{n > 0 ? <>ข้อสอบ <b className="font-semibold">{n} ข้อ</b> ในชุดนี้จะถูกลบไปด้วย และกู้คืนไม่ได้</> : "ชุดนี้ยังไม่มีข้อสอบ ลบแล้วกู้คืนไม่ได้"}</p>
      {/* nowrap: เบราว์เซอร์ตัดคำไทยเป็น "ผลกระ / ทบ" ที่ 853×480 */}
      <NoteBox icon="file">เอกสารต้นทางและข้อสอบในหน้าเอกสารไม่ได้รับ<span className="whitespace-nowrap">ผลกระทบ</span></NoteBox>
      {del.isError && <ErrorBox>ลบไม่สำเร็จ · {errorText(del.error, TITLE_ERROR)}</ErrorBox>}
      <DialogActions>
        <Button onClick={close} disabled={del.isPending}>ยกเลิก</Button>
        <Button tone="bad" onClick={() => set && del.mutate(set)} disabled={del.isPending}>
          <Icon name="trash" />{del.isPending ? "กำลังลบ…" : n > 0 ? "ลบชุดและข้อสอบในชุด" : "ลบชุด"}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
