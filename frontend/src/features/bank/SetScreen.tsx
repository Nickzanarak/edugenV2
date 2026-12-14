"use client";
// ชุดข้อสอบ /bank/[setId] (02 §5.10)
// - หัว: ‹ คลังข้อสอบ · ชื่อชุด · "4 ข้อ จาก 1 เอกสาร…" · "เพิ่มข้อเอง" · "ส่งออก PDF"
// - รายการข้อ: เลขข้อ · โจทย์ · ตัวเลือก (ข้อถูกพื้นเขียว ✓ + คำ "เฉลย") · คำอธิบาย · ที่มา (ชื่อเอกสาร / "(ลบเอกสารแล้ว)" / "เพิ่มเอง")
//   · ปุ่ม "แก้ไข" (ฟอร์มเปิดแทนที่ข้อนั้น) / "ลบข้อ" (ป๊อปอัปยืนยัน) เห็นตลอด
// - ที่มาโชว์แค่ชื่อเอกสาร ไม่โชว์หน้า (02 §7 ข้อ 8)
// - สภาพ: กำลังโหลด · ไม่พบชุด · พัง + ลองใหม่ · ว่าง · ปกติ
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { errorCode } from "@/shared/api/client";
import { errorText } from "@/shared/api/errors";
import { Button, ButtonLink } from "@/shared/ui/Button";
import { Dialog, DialogActions } from "@/shared/ui/Dialog";
import { Icon } from "@/shared/ui/Icon";
import { ErrorBox } from "@/shared/ui/Notice";
import { Skeleton } from "@/shared/ui/Skeleton";
import { EmptyState, ErrorState } from "@/shared/ui/StatusBox";
import { useToast } from "@/shared/ui/Toast";
import { bankKeys, CHOICE_LETTERS, countLine, deleteQuestion, useSet, type BankQuestion, type SetDetail } from "./api";
import { ExportDialog, type ExportTarget } from "./ExportDialog";
import { QuestionForm } from "./QuestionForm";

type FormState = { kind: "add" } | { kind: "edit"; qId: string } | null;

function BackLink() {
  return (
    <Link className="inline-flex items-center gap-1 justify-self-start py-1 pr-2 font-medium hover:underline hover:underline-offset-4" href="/bank">
      <Icon name="back" size={20} />คลังข้อสอบ
    </Link>
  );
}

export function SetScreen() {
  const { setId } = useParams<{ setId: string }>();
  const qc = useQueryClient();
  const { showToast } = useToast();
  const detail = useSet(setId);
  const [form, setForm] = useState<FormState>(null);
  const [exporting, setExporting] = useState<ExportTarget | null>(null);
  const [deleting, setDeleting] = useState<BankQuestion | null>(null);
  const [fresh, setFresh] = useState<string | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  const title = detail.data?.set.title;
  useEffect(() => {
    if (title) document.title = `${title} | คลังข้อสอบ | EduGen`;
  }, [title]);

  // ข้อใหม่ / ข้อที่แก้แล้ว: เลื่อนจอไปหา (ข้อใหม่ต่อท้ายชุด อาจอยู่นอกจอ)
  useEffect(() => {
    if (fresh) document.getElementById(`bq-${fresh}`)?.scrollIntoView({ block: "nearest" });
  }, [fresh]);

  /** แก้ชุดที่จำไว้ทันที แล้วให้โหลดตัวเลขจริงใหม่ (จาก N เอกสาร · รายการในหน้าคลัง) */
  function patch(fn: (d: SetDetail) => SetDetail) {
    qc.setQueryData<SetDetail>(bankKeys.one(setId), (d) => (d ? fn(d) : d));
    void qc.invalidateQueries({ queryKey: bankKeys.all });
  }

  function onAdded(q: BankQuestion) {
    patch((d) => ({ set: { ...d.set, questionCount: d.set.questionCount + 1 }, items: [...d.items, q] }));
    setForm(null);
    setFresh(q.qId);
    showToast("เพิ่มข้อแล้ว");
  }

  function onEdited(q: BankQuestion) {
    patch((d) => ({ ...d, items: d.items.map((x) => (x.qId === q.qId ? q : x)) }));
    setForm(null);
    setFresh(q.qId);
    showToast("บันทึกการแก้ไขแล้ว");
    window.setTimeout(() => document.getElementById(`bq-edit-${q.qId}`)?.focus(), 0);
  }

  function onRemoved(qId: string) {
    patch((d) => ({ set: { ...d.set, questionCount: Math.max(0, d.set.questionCount - 1) }, items: d.items.filter((x) => x.qId !== qId) }));
    if (form?.kind === "edit" && form.qId === qId) setForm(null);
    showToast("ลบข้อแล้ว");
    window.setTimeout(() => heading.current?.focus(), 0);
  }

  if (detail.isPending) {
    return (
      <Shell>
        <div className="grid gap-3" aria-busy="true" aria-label="กำลังโหลดชุดข้อสอบ">
          <Skeleton height={44} width="55%" />
          <Skeleton height={24} width="30%" />
          {[0, 1, 2].map((i) => <Skeleton key={i} height={150} className="mt-4" />)}
        </div>
      </Shell>
    );
  }

  if (detail.isError && !detail.data) {
    const missing = errorCode(detail.error) === "set_not_found";
    return (
      <Shell>
        {missing ? (
          <EmptyState tint="plain" icon="find" title="ไม่พบชุดข้อสอบนี้" headingLevel={1}
            action={<ButtonLink tone="blue" href="/bank">ไปคลังข้อสอบ</ButtonLink>}>
            <p>ชุดนี้อาจถูกลบไปแล้ว หรือลิงก์นี้ไม่ใช่ชุดของบัญชีที่เข้าสู่ระบบอยู่</p>
          </EmptyState>
        ) : (
          <ErrorState tag="โหลดชุดข้อสอบไม่สำเร็จ" title="เปิดชุดข้อสอบนี้ไม่ได้ตอนนี้" headingLevel={1}
            actions={<Button tone="blue" onClick={() => void detail.refetch()}><Icon name="retry" />ลองใหม่</Button>}>
            <p>ข้อสอบในชุดยังอยู่ครบ แค่ดึงมาไม่สำเร็จ · {errorText(detail.error)}</p>
          </ErrorState>
        )}
      </Shell>
    );
  }

  const { set, items } = detail.data;
  const adding = form?.kind === "add";

  return (
    <Shell>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 ref={heading} tabIndex={-1} className="mt-0.5 [overflow-wrap:anywhere]">{set.title}</h1>
          <p className="mt-1 text-ink2">{countLine(set)}</p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Button tone="blue" onClick={() => setForm({ kind: "add" })} aria-expanded={adding}>
            <Icon name="plus" />เพิ่มข้อเอง
          </Button>
          <Button onClick={() => setExporting({ setId: set.setId, title: set.title })} disabled={items.length === 0}>
            <Icon name="file" />ส่งออก PDF
          </Button>
        </div>
      </div>

      {adding && (
        <QuestionForm key="add" setId={setId} onSaved={onAdded} onCancel={() => setForm(null)} />
      )}

      {items.length === 0 ? (
        !adding && (
          <EmptyState tint="plain" icon="save" title="ชุดนี้ยังไม่มีข้อสอบ">
            <p>กด “เก็บลงคลัง” ใต้ข้อสอบในหน้าข้อสอบของเอกสาร หรือกด “เพิ่มข้อเอง” ด้านบน</p>
          </EmptyState>
        )
      ) : (
        <ol className="border-t-2 border-soft">
          {items.map((q, i) =>
            form?.kind === "edit" && form.qId === q.qId ? (
              <li key={q.qId} className="py-5 border-b-2 border-soft">
                <QuestionForm key={q.qId} setId={setId} editing={q} number={i + 1}
                  onSaved={onEdited} onCancel={() => {
                    setForm(null);
                    window.setTimeout(() => document.getElementById(`bq-edit-${q.qId}`)?.focus(), 0);
                  }} />
              </li>
            ) : (
              <QuestionItem key={q.qId} q={q} no={i + 1} fresh={q.qId === fresh}
                onEdit={() => setForm({ kind: "edit", qId: q.qId })} onDelete={() => setDeleting(q)} />
            ),
          )}
        </ol>
      )}

      <ExportDialog target={exporting} onClose={() => setExporting(null)} />
      <DeleteQuestionDialog setId={setId} q={deleting} onClose={() => setDeleting(null)} onDeleted={onRemoved} />
    </Shell>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <main className="pt-5.5 pb-30">
      <div className="wrap max-w-page grid gap-5.5">
        <div className="pt-4"><BackLink /></div>
        {children}
      </div>
    </main>
  );
}

/** ข้อ 1 ข้อในชุด */
function QuestionItem({ q, no, fresh, onEdit, onDelete }: {
  q: BankQuestion; no: number; fresh: boolean; onEdit: () => void; onDelete: () => void;
}) {
  const options = q.type === "tf"
    ? [{ key: "true", mark: "จ", text: "จริง" }, { key: "false", mark: "ท", text: "เท็จ" }]
    : (q.choices ?? []).map((c, i) => ({ key: CHOICE_LETTERS[i], mark: CHOICE_LETTERS[i], text: c }));
  const answer = q.type === "tf" ? q.answer.toLowerCase() : q.answer;

  return (
    <li id={`bq-${q.qId}`} className={`grid gap-2.5 py-5 px-1 border-b-2 border-soft scroll-mt-24 scroll-mb-6${fresh ? " animate-rise" : ""}`}>
      <div className="grid grid-cols-[40px_1fr_auto] gap-3 items-start max-sm:grid-cols-[40px_1fr]">
        <span className="size-9.5 grid place-items-center rounded-full border-2 border-line font-head font-medium">{no}</span>
        <p className="font-head font-medium text-[1.12rem] whitespace-pre-line [overflow-wrap:anywhere] pt-0.5">{q.question}</p>
        <span className="flex gap-2 max-sm:col-span-full max-sm:pl-13">
          <Button id={`bq-edit-${q.qId}`} size="sm" onClick={onEdit} aria-label={`แก้ไขข้อ ${no}`}>
            <Icon name="pen" size={20} />แก้ไข
          </Button>
          <Button size="sm" onClick={onDelete} aria-label={`ลบข้อ ${no}`}>
            <Icon name="trash" size={20} />ลบข้อ
          </Button>
        </span>
      </div>
      <ul className="grid gap-1.5 pl-13 max-md:pl-0">
        {options.map((o) => {
          const right = o.key === answer;
          return (
            <li key={o.key}
              className={
                "grid grid-cols-[34px_1fr_auto] gap-2.5 items-center px-2.5 py-1.5 rounded-lg border-2 " +
                (right ? "bg-good-tint border-good" : "border-transparent")
              }>
              <span
                className={
                  "size-7.5 grid place-items-center rounded-full border-2 font-head font-medium text-sm " +
                  (right ? "bg-mint border-ink" : "border-line")
                }
                aria-hidden="true">
                {o.mark}
              </span>
              <span className="[overflow-wrap:anywhere]">{o.text}</span>
              {right && (
                <span className="inline-flex items-center gap-1 font-head font-semibold text-good">
                  <Icon name="check" size={20} stroke={3} />เฉลย
                </span>
              )}
            </li>
          );
        })}
      </ul>
      <div className="grid gap-2 pl-13 max-md:pl-0 justify-items-start">
        {q.explain && (
          <p className="justify-self-stretch px-3.5 py-2.5 rounded-lg bg-wash whitespace-pre-line [overflow-wrap:anywhere]">
            <b className="font-head font-medium">คำอธิบาย</b> {q.explain}
          </p>
        )}
        <SourceLine q={q} />
      </div>
    </li>
  );
}

function SourceLine({ q }: { q: BankQuestion }) {
  if (!q.source) {
    return <span className="inline-flex items-center gap-1.5 text-sm font-medium"><Icon name="pen" size={18} />เพิ่มเอง</span>;
  }
  return (
    <span className="inline-flex items-start gap-1.5 text-sm font-medium [overflow-wrap:anywhere]">
      <Icon name="file" size={18} className="mt-0.5" />
      จาก {q.source.fileName || "เอกสาร"}{q.sourceDeleted && " (ลบเอกสารแล้ว)"}
    </span>
  );
}

/** ป๊อปอัปลบข้อ · ข้อถูกลบไปแล้ว (question_not_found) = ถือว่าลบสำเร็จ */
function DeleteQuestionDialog({ setId, q, onClose, onDeleted }: {
  setId: string; q: BankQuestion | null; onClose: () => void; onDeleted: (qId: string) => void;
}) {
  const del = useMutation({
    mutationFn: async (x: BankQuestion) => {
      try {
        await deleteQuestion(setId, x.qId);
      } catch (e) {
        if (errorCode(e) !== "question_not_found") throw e;
      }
    },
    onSuccess: (_r, x) => {
      onClose();
      onDeleted(x.qId);
    },
  });
  const close = () => { if (!del.isPending) { del.reset(); onClose(); } };

  return (
    <Dialog open={!!q} onClose={close} alert busy={del.isPending} title="ลบข้อนี้ใช่ไหม">
      <p className="px-3.5 py-2.5 rounded-lg bg-wash font-medium line-clamp-3 [overflow-wrap:anywhere]">{q?.question}</p>
      {/* nowrap: เบราว์เซอร์ตัดคำไทยเป็น "ผลกระ / ทบ" */}
      <p>ข้อนี้จะหายจากชุดนี้ และกู้คืนไม่ได้ · ข้อสอบในหน้าเอกสารไม่ได้รับ<span className="whitespace-nowrap">ผลกระทบ</span></p>
      {del.isError && (
        <ErrorBox>ลบไม่สำเร็จ · {errorText(del.error, { set_not_found: "ไม่พบชุดนี้แล้ว อาจถูกลบไป" })}</ErrorBox>
      )}
      <DialogActions>
        <Button onClick={close} disabled={del.isPending}>ยกเลิก</Button>
        <Button tone="bad" onClick={() => q && del.mutate(q)} disabled={del.isPending}>
          <Icon name="trash" />{del.isPending ? "กำลังลบ…" : "ลบข้อ"}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
