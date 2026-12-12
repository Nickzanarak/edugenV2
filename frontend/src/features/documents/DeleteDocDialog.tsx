"use client";
// ป๊อปอัปลบเอกสาร (02 §5.4 · §5.11): บอกรายการที่จะหาย จากตัวเลขในแถว (ไม่ต้องเรียก API นับ)
// + "ข้อที่เก็บลงคลังไว้แล้วจะยังอยู่" (ไม่มีจำนวน เพราะหลังบ้านไม่นับข้อในคลังต่อเอกสาร) · ปุ่มยืนยันสีแดง
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { errorText } from "@/shared/api/errors";
import { Button } from "@/shared/ui/Button";
import { Dialog, DialogActions } from "@/shared/ui/Dialog";
import { Icon } from "@/shared/ui/Icon";
import { ErrorBox, NoteBox } from "@/shared/ui/Notice";
import { useToast } from "@/shared/ui/Toast";
import { deleteDocument, docKeys, patchListCache, type DocListItem } from "./api";

/** รายการที่จะหาย · โชว์เฉพาะที่มี */
export function lossList(d: DocListItem): string[] {
  const out: string[] = [];
  if (d.summaryState === "done") out.push("สรุป");
  const q = d.quizStats;
  if (q.questionCount > 0) {
    out.push(q.submitCount > 0
      ? `ข้อสอบ ${q.questionCount} ข้อ และผลสอบที่ส่งไปแล้ว ${q.submitCount} ครั้ง`
      : `ข้อสอบ ${q.questionCount} ข้อ`);
  }
  if (d.qaCount > 0) out.push(`ถาม-ตอบ ${d.qaCount} ข้อ`);
  if (d.hasNote) out.push("โน้ต");
  return out;
}

/** onDeleted: ลบสำเร็จ (แถวหายไปพร้อมปุ่ม ••• ที่เปิดป๊อปอัป หน้าต้องย้ายโฟกัสไปที่อื่นเอง) */
export function DeleteDocDialog({ doc, onClose, onDeleted }: {
  doc: DocListItem | null; onClose: () => void; onDeleted?: () => void;
}) {
  const qc = useQueryClient();
  const { showToast } = useToast();
  const del = useMutation({
    mutationFn: (d: DocListItem) => deleteDocument(d.docId),
    onSuccess: (_r, d) => {
      patchListCache(qc, (items) => items.filter((x) => x.docId !== d.docId));
      qc.removeQueries({ queryKey: docKeys.one(d.docId) });
      void qc.invalidateQueries({ queryKey: docKeys.list });
      showToast("ลบเอกสารแล้ว");
      onClose();
      onDeleted?.();
    },
  });

  const close = () => { if (!del.isPending) { del.reset(); onClose(); } };
  const losses = doc ? lossList(doc) : [];

  return (
    <Dialog open={!!doc} onClose={close} alert busy={del.isPending} title={<>ลบ “{doc?.fileName}” ใช่ไหม</>}>
      <p>ทุกอย่างในเอกสารนี้จะหายไปด้วย และกู้คืนไม่ได้</p>
      {losses.length > 0 && <ul className="list-disc pl-[1.2em]">{losses.map((l) => <li key={l}>{l}</li>)}</ul>}
      <NoteBox icon="save">ข้อที่เก็บลงคลังไว้แล้วจะยังอยู่ในคลังข้อสอบ</NoteBox>
      {del.isError && <ErrorBox>ลบไม่สำเร็จ · {errorText(del.error)}</ErrorBox>}
      <DialogActions>
        <Button onClick={close} disabled={del.isPending}>ยกเลิก</Button>
        <Button tone="bad" onClick={() => doc && del.mutate(doc)} disabled={del.isPending}>
          <Icon name="trash" />{del.isPending ? "กำลังลบ…" : "ลบเอกสาร"}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
