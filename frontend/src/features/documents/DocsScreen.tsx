"use client";
// เอกสารของฉัน (02 §5.4 · แทนแถบประวัติเดิม S1–S7)
// - สภาพ: กำลังโหลด (แถวเทา 4 แถว) · พัง + ลองใหม่ (แก้บั๊ก 4 ที่เคยโชว์ "ว่าง" ตอนพัง) · ว่าง · ปกติ
// - ทีละ 30 + "ดูเพิ่ม" (ไม่บอกว่าเหลืออีกกี่ชิ้น เพราะหลังบ้านไม่นับทั้งหมด) · nextCursor = null ซ่อนปุ่ม
// - เมนู ••• เปลี่ยนชื่อ (แก้ในแถว) · ลบเอกสาร (ป๊อปอัปบอกสิ่งที่หาย)
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { errorCode } from "@/shared/api/client";
import { errorText } from "@/shared/api/errors";
import { whenShort } from "@/shared/format";
import { Button, ButtonLink } from "@/shared/ui/Button";
import { Icon } from "@/shared/ui/Icon";
import { MoreMenu } from "@/shared/ui/MoreMenu";
import { FieldError } from "@/shared/ui/Notice";
import { Skeleton } from "@/shared/ui/Skeleton";
import { EmptyState, ErrorState } from "@/shared/ui/StatusBox";
import { useToast } from "@/shared/ui/Toast";
import { docKeys, patchListCache, renameDocument, useDocumentList, type DocCover, type DocListItem } from "./api";
import { DeleteDocDialog } from "./DeleteDocDialog";
import { FileBadge, sizeLine, StatusChips } from "./labels";

// แถวเอกสาร: ชื่อ (กว้างสุด) · ป้าย · วันที่ · ปุ่ม ••• · จอแคบซ่อนป้าย จอเล็กซ่อนวันที่
const ROW =
  "relative grid grid-cols-[1fr_auto_110px_52px] gap-4.5 items-center px-1.5 py-2.5 border-b-2 border-soft hover:bg-wash " +
  "max-md:grid-cols-[1fr_90px_52px] max-sm:grid-cols-[1fr_52px]";

export function DocsScreen() {
  const list = useDocumentList(true);
  const qc = useQueryClient();
  const [deleting, setDeleting] = useState<DocListItem | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const moreFailed = list.isFetchNextPageError;

  // cursor ชี้เอกสารที่ถูกลบไปแล้ว → โหลดรายการใหม่ตั้งแต่ต้น (03 รอบ ฉ)
  useEffect(() => {
    if (moreFailed && errorCode(list.error) === "bad_cursor") void qc.resetQueries({ queryKey: docKeys.list });
  }, [moreFailed, list.error, qc]);

  let body: React.ReactNode;
  if (list.isPending) {
    body = (
      <div aria-busy="true" aria-label="กำลังโหลดรายการเอกสาร">
        {[0, 1, 2, 3].map((i) => <Skeleton key={i} height={76} className="mb-2.5" />)}
      </div>
    );
  } else if (list.isError && !list.data) {
    body = (
      <ErrorState tag="โหลดรายการไม่สำเร็จ" title="ดึงรายการเอกสารไม่ได้ตอนนี้"
        actions={<Button tone="blue" onClick={() => void list.refetch()}><Icon name="retry" />ลองใหม่</Button>}>
        {/* list_failed ข้อความกลางเขียน "ดึงรายการไม่สำเร็จ" ซ้ำกับประโยคหน้า → ใช้ข้อความสั้นแทน */}
        <p>เอกสารของคุณยังอยู่ครบ แค่ดึงรายการไม่สำเร็จ · {errorText(list.error, { list_failed: "กดลองใหม่อีกครั้ง" })}</p>
      </ErrorState>
    );
  } else if (!items.length) {
    body = (
      <EmptyState icon="file" title="ยังไม่มีเอกสาร"
        action={<ButtonLink tone="blue" size="lg" href="/">สร้างเอกสารแรก</ButtonLink>}>
        <p>อัปโหลด PDF หรือพิมพ์เนื้อหาเอง แล้วเอกสารจะมาอยู่ที่นี่ พร้อมสรุปและข้อสอบ</p>
      </EmptyState>
    );
  } else {
    body = (
      <>
        <ul className="border-t-2 border-soft">
          {items.map((d) => <DocRow key={d.docId} doc={d} onDelete={() => setDeleting(d)} />)}
        </ul>
        {moreFailed && errorCode(list.error) !== "bad_cursor" && (
          <FieldError className="justify-center mt-4">โหลดเพิ่มไม่สำเร็จ · {errorText(list.error)}</FieldError>
        )}
        {list.hasNextPage && (
          <div className="grid justify-items-center gap-1.5 mt-5.5">
            <Button onClick={() => void list.fetchNextPage()} disabled={list.isFetchingNextPage}>
              {list.isFetchingNextPage ? "กำลังโหลด…" : moreFailed ? "ลองโหลดเพิ่มอีกครั้ง" : "ดูเพิ่ม"}
            </Button>
            <p className="text-ink2 text-sm">โหลดครั้งละ 30 ชิ้น</p>
          </div>
        )}
      </>
    );
  }

  return (
    <main className="pt-5.5 pb-30">
      <div className="wrap max-w-wide">
        <div className="flex flex-wrap items-end justify-between gap-5 mb-4.5">
          <div>
            <h1 ref={heading} tabIndex={-1}>เอกสารของฉัน</h1>
            <p className="mt-1 text-ink2">เรียงจากที่ใช้ล่าสุด</p>
          </div>
          <ButtonLink tone="blue" href="/"><Icon name="plus" />เอกสารใหม่</ButtonLink>
        </div>
        {body}
      </div>
      <DeleteDocDialog doc={deleting} onClose={() => setDeleting(null)}
        onDeleted={() => window.setTimeout(() => heading.current?.focus(), 0)} />
    </main>
  );
}

function DocRow({ doc, onDelete }: { doc: DocListItem; onDelete: () => void }) {
  const [renaming, setRenaming] = useState(false);
  const link = useRef<HTMLAnchorElement>(null);
  // เปลี่ยนชื่อเสร็จ/ยกเลิก ช่องพิมพ์หายไป → ย้ายโฟกัสกลับมาที่ชื่อเอกสารในแถวเดิม
  const endRename = () => {
    setRenaming(false);
    window.setTimeout(() => link.current?.focus(), 0);
  };
  return (
    <li className={ROW}>
      {renaming ? (
        <RenameBox doc={doc} onDone={endRename} />
      ) : (
        <Link ref={link} className="group grid grid-cols-[56px_1fr] gap-4 items-center py-1 rounded-sm min-w-0" href={`/docs/${doc.docId}/summary`}>
          <FileBadge type={doc.sourceType} />
          <span>
            <b className="block font-head font-medium text-[1.12rem] [overflow-wrap:anywhere] group-hover:underline underline-offset-4">{doc.fileName}</b>
            <small className="text-ink2 text-sm">{sizeLine(doc)}</small>
          </span>
        </Link>
      )}
      <span className="flex flex-wrap gap-2 justify-end max-md:hidden"><StatusChips doc={doc} /></span>
      <span className="text-sm font-medium text-right max-sm:hidden">{whenShort(doc.updatedAt)}</span>
      <MoreMenu
        label={`จัดการเอกสาร ${doc.fileName}`}
        items={[
          { label: "เปลี่ยนชื่อ", icon: "pen", onSelect: () => setRenaming(true) },
          { label: "ลบเอกสาร", icon: "trash", onSelect: onDelete, danger: true },
        ]}
      />
    </li>
  );
}

const RENAME_ERRORS = {
  name_empty: "ชื่อเอกสารว่างไม่ได้",
  name_too_long: "ชื่อยาวเกิน 200 ตัวอักษร",
};

/** เปลี่ยนชื่อในแถว: Enter บันทึก · Esc ยกเลิก · ลำดับในรายการไม่ขยับ (หลังบ้านไม่แตะ updatedAt) */
function RenameBox({ doc, onDone }: { doc: DocListItem; onDone: () => void }) {
  const qc = useQueryClient();
  const { showToast } = useToast();
  const [name, setName] = useState(doc.fileName);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => { input.current?.focus(); input.current?.select(); }, []);

  const save = useMutation({
    mutationFn: (fileName: string) => renameDocument(doc.docId, fileName),
    onSuccess: (r) => {
      patchListCache(qc, (items) => items.map((x) => (x.docId === r.docId ? { ...x, fileName: r.fileName } : x)));
      qc.setQueryData<DocCover>(docKeys.one(r.docId), (c) => (c ? { ...c, fileName: r.fileName } : c));
      showToast("เปลี่ยนชื่อแล้ว");
      onDone();
    },
  });

  const submit = () => {
    const v = name.trim();
    if (v === doc.fileName) return onDone();
    save.mutate(v);
  };
  const localErr = !name.trim() ? RENAME_ERRORS.name_empty : name.trim().length > 200 ? RENAME_ERRORS.name_too_long : null;
  const err = save.isError ? errorText(save.error, RENAME_ERRORS) : null;

  return (
    <div className="grid grid-cols-[56px_1fr] gap-4 items-center">
      <FileBadge type={doc.sourceType} />
      <div className="grid gap-1.5">
        <div className="flex flex-wrap gap-2 items-center">
          <label className="sr-only" htmlFor={`rn-${doc.docId}`}>ชื่อเอกสารใหม่</label>
          <input
            id={`rn-${doc.docId}`}
            ref={input}
            className="flex-1 min-w-[min(320px,100%)] bg-white px-3 py-1.5 border-2 border-blue rounded-md font-head text-md"
            value={name}
            maxLength={220}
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
