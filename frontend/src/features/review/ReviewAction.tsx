"use client";
// ปุ่มท้ายแถวของช่วงในกล่องผลวิเคราะห์ (05-plan07 ข้อ 5.4) · สภาพมาจาก reviewButton() ใน state.ts
import type { ReactNode } from "react";
import { Button } from "@/shared/ui/Button";
import { Icon } from "@/shared/ui/Icon";
import { JOB_REASON, type AnalysisRange } from "@/features/quiz/api";
import type { DocReview } from "./api";
import { reviewButton } from "./state";

const NOTE = "text-sm text-ink2";

export function ReviewAction({ r, review, starting, startError, onStart, onOpen }: {
  r: AnalysisRange;
  review: DocReview;
  /** กำลังส่งคำขอเริ่มงานของช่วงนี้ */
  starting: boolean;
  /** error ของคำขอเริ่มงานของช่วงนี้ (ถ้ามี) */
  startError: ReactNode;
  onStart: (chunk: number) => void;
  onOpen: (chunk: number) => void;
}) {
  const state = reviewButton(r, review);
  const entry = review.ranges[String(r.chunk)];

  let body: ReactNode = null;
  switch (state) {
    case "start":
      body = (
        <Button size="sm" tone="pink" disabled={starting} onClick={() => onStart(r.chunk)}>
          <Icon name="retry" size={20} />{starting ? "กำลังเริ่ม…" : "ทบทวน"}
        </Button>
      );
      break;
    case "running":
      body = <Button size="sm" disabled><Icon name="clock" size={20} />กำลังออกข้อทบทวน…</Button>;
      break;
    case "busy":
      body = (
        <>
          <Button size="sm" disabled><Icon name="retry" size={20} />ทบทวน</Button>
          <p className={NOTE}>รอข้อทบทวนช่วงอื่นเสร็จก่อน</p>
        </>
      );
      break;
    case "error":
      body = (
        <>
          <Button size="sm" tone="pink" disabled={starting} onClick={() => onStart(r.chunk)}>
            <Icon name="retry" size={20} />{starting ? "กำลังเริ่มใหม่…" : "ลองใหม่"}
          </Button>
          <p className="text-sm text-bad font-medium">
            ออกข้อทบทวนไม่สำเร็จ: {JOB_REASON[review.job?.errorCode ?? ""] ?? "เกิดข้อผิดพลาด"}
          </p>
        </>
      );
      break;
    case "continue":
      body = (
        <Button size="sm" tone="pink" onClick={() => onOpen(r.chunk)}>
          ทบทวนต่อ<Icon name="next" size={20} />
        </Button>
      );
      break;
    case "done":
      body = (
        <>
          <Button size="sm" tone="mint" onClick={() => onOpen(r.chunk)}>
            <Icon name="check" size={20} />ทบทวนแล้ว
          </Button>
          {entry && entry.firstTryCorrect !== null && (
            <p className={NOTE}>ครั้งแรกถูก {entry.firstTryCorrect}/{entry.got}</p>
          )}
        </>
      );
      break;
    case "none":
      return null;
  }

  return (
    <div className="grid justify-items-end gap-1 text-right max-md:justify-items-start max-md:text-left">
      {body}
      {startError}
    </div>
  );
}
