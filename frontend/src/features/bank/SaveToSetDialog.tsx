"use client";
// ป๊อปอัป "เก็บข้อนี้ลงชุดไหน" (02 §5.7 · ปุ่ม "เก็บลงคลัง" ใต้ข้อสอบ)
// - รายชื่อชุด + จำนวนข้อ · ชุดที่มีข้อนี้แล้วกดไม่ได้ ("มีข้อนี้ในชุดแล้ว") · หรือพิมพ์ชื่อสร้างชุดใหม่
// - ชุดใหม่ = POST /bank/sets แล้วค่อยเก็บ · โจทย์คล้ายข้อในชุด = duplicate 409 → บอกใต้ตัวเลือก (หลังบ้านกันซ้ำในชุดเท่านั้น)
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { errorCode } from "@/shared/api/client";
import { errorText } from "@/shared/api/errors";
import { Button } from "@/shared/ui/Button";
import { Dialog, DialogActions } from "@/shared/ui/Dialog";
import { Icon } from "@/shared/ui/Icon";
import { ErrorBox, FieldError } from "@/shared/ui/Notice";
import { Skeleton } from "@/shared/ui/Skeleton";
import { addFromQuiz, bankKeys, createSet, listSets, SET_TITLE_MAX, type BankSet } from "./api";

const NEW = "__new__";

const SAVE_ERROR: Record<string, string> = {
  duplicate: "ชุดนี้มีข้อที่โจทย์คล้ายกันอยู่แล้ว เลือกชุดอื่นหรือสร้างชุดใหม่",
  title_empty: "ตั้งชื่อชุดใหม่ก่อน",
  title_too_long: `ชื่อชุดยาวเกิน ${SET_TITLE_MAX} ตัวอักษร`,
  set_not_found: "ไม่พบชุดนี้แล้ว อาจถูกลบไป เลือกชุดอื่น",
  question_not_found: "ไม่พบข้อนี้ในข้อสอบแล้ว",
  not_found: "ไม่พบเอกสารนี้แล้ว",
  network: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ตรวจสอบอินเทอร์เน็ตแล้วกดใหม่",
  server: "เซิร์ฟเวอร์ขัดข้อง กดใหม่อีกครั้ง",
};

export type SaveTarget = { docId: string; qid: string; question: string };

/** เปิดเมื่อ target ไม่ใช่ null · onSaved ได้ชื่อชุดที่เก็บ (ไว้ทำ toast) */
export function SaveToSetDialog({ target, onClose, onSaved }: {
  target: SaveTarget | null;
  onClose: () => void;
  onSaved: (qid: string, setTitle: string) => void;
}) {
  return (
    <Dialog open={target !== null} onClose={onClose} title="เก็บข้อนี้ลงชุดไหน">
      {target && <Body key={target.qid} target={target} onClose={onClose} onSaved={onSaved} />}
    </Dialog>
  );
}

function Body({ target, onClose, onSaved }: {
  target: SaveTarget; onClose: () => void; onSaved: (qid: string, setTitle: string) => void;
}) {
  const qc = useQueryClient();
  const { docId, qid } = target;
  const sets = useQuery({
    queryKey: bankKeys.setsFor(docId, qid),
    queryFn: () => listSets({ docId, qid }),
    staleTime: 0,
  });
  const [picked, setPicked] = useState<string | null>(null);
  const [title, setTitle] = useState("");

  const items = sets.data?.items ?? [];
  const firstFree = items.find((s) => !s.hasQuestion)?.setId ?? NEW;
  const choice = picked ?? (sets.data ? firstFree : null);
  const newTitle = title.trim();

  const save = useMutation({
    mutationFn: async (): Promise<string> => {
      if (choice === NEW) {
        const made = await createSet(newTitle);
        // ชุดสร้างแล้ว ถ้าเก็บข้อไม่สำเร็จ ให้ชุดใหม่ขึ้นในรายการ และเลือกไว้ให้กดซ้ำ
        setPicked(made.setId);
        setTitle("");
        await addFromQuiz(made.setId, { docId, qid });
        return made.title;
      }
      const set = items.find((s) => s.setId === choice);
      await addFromQuiz(choice ?? "", { docId, qid });
      return set?.title ?? "";
    },
    onSuccess: (setTitle) => {
      void qc.invalidateQueries({ queryKey: bankKeys.all });
      onSaved(qid, setTitle);
    },
    onError: (err) => {
      void qc.invalidateQueries({ queryKey: bankKeys.all });
      if (errorCode(err) === "set_not_found") setPicked(null);
    },
  });

  const canSave = choice !== null && !save.isPending && (choice !== NEW || newTitle.length > 0);

  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (canSave) save.mutate();
      }}
    >
      <p className="text-ink2 line-clamp-3 [overflow-wrap:anywhere]">{target.question}</p>

      {sets.isPending && (
        <div className="grid gap-3" aria-busy="true" aria-label="กำลังโหลดรายชื่อชุด">
          <Skeleton height={60} className="rounded-2xl" />
          <Skeleton height={60} className="rounded-2xl" />
        </div>
      )}

      {sets.isError && (
        <div className="grid gap-3 justify-items-start">
          <ErrorBox>โหลดรายชื่อชุดไม่สำเร็จ {errorText(sets.error, SAVE_ERROR)}</ErrorBox>
          <Button size="sm" onClick={() => void sets.refetch()}><Icon name="retry" size={20} />ลองใหม่</Button>
        </div>
      )}

      {sets.data && items.length > 0 && (
        <fieldset className="grid gap-2.5">
          <legend className="sr-only">ชุดข้อสอบ</legend>
          {items.map((s) => (
            <SetTile key={s.setId} set={s} checked={choice === s.setId} onPick={() => setPicked(s.setId)} />
          ))}
        </fieldset>
      )}

      {sets.data && (
        <div className="grid gap-1.5">
          <label htmlFor="new-set-title" className="font-medium">
            {items.length > 0 ? "หรือสร้างชุดใหม่" : "ยังไม่มีชุดข้อสอบ ตั้งชื่อชุดแรกได้เลย"}
          </label>
          <input
            id="new-set-title"
            value={title}
            maxLength={SET_TITLE_MAX}
            placeholder="ตั้งชื่อชุดใหม่ เช่น ทบทวนก่อนสอบกลางภาค"
            onFocus={() => setPicked(NEW)}
            onChange={(e) => { setTitle(e.target.value); setPicked(NEW); }}
            className={
              "w-full min-h-12.5 px-3.5 py-2 bg-white border-2 rounded-md text-md " +
              (choice === NEW ? "border-blue" : "border-line")
            }
          />
        </div>
      )}

      {save.isError && <FieldError>{errorText(save.error, SAVE_ERROR)}</FieldError>}

      <DialogActions>
        <Button onClick={onClose}>ยกเลิก</Button>
        <Button tone="blue" type="submit" disabled={!canSave}>
          {save.isPending ? "กำลังเก็บ…" : "เก็บลงชุด"}
        </Button>
      </DialogActions>
    </form>
  );
}

/** ชุด 1 แถว (ปุ่มเลือกแบบวิทยุ) · ชุดที่มีข้อนี้แล้วกดไม่ได้ */
function SetTile({ set, checked, onPick }: { set: BankSet; checked: boolean; onPick: () => void }) {
  const has = set.hasQuestion === true;
  return (
    <label className="group relative block">
      <input
        type="radio" name="bank-set" value={set.setId} checked={checked && !has} disabled={has}
        onChange={onPick} className="peer absolute opacity-0 size-0"
      />
      <span
        className={
          "grid gap-0.5 px-4 py-2.5 mb-1 bg-white border-2 border-line rounded-2xl shadow-edge-4 shadow-line cursor-pointer " +
          "peer-checked:bg-blue-tint peer-checked:border-blue peer-checked:shadow-blue " +
          "peer-focus-visible:outline-3 peer-focus-visible:outline-blue peer-focus-visible:outline-offset-3 " +
          "peer-disabled:bg-off peer-disabled:border-dashed peer-disabled:shadow-none peer-disabled:cursor-not-allowed"
        }
      >
        <b className="font-head font-medium text-lg flex items-center gap-2 [overflow-wrap:anywhere]">
          {checked && !has && <Icon name="check" size={20} stroke={3} />}
          {set.title}
        </b>
        <small className="text-sm font-medium text-ink2 group-has-disabled:text-ink">
          {has ? "มีข้อนี้ในชุดแล้ว" : `${set.questionCount} ข้อ`}
        </small>
      </span>
    </label>
  );
}
