// คำบนป้ายของเอกสาร ใช้ร่วมกันในหน้าแรก (เอกสารล่าสุด) และเอกสารของฉัน (02 §5.4)
import { Chip, type ChipColor } from "@/shared/ui/Chip";
import type { DocListItem } from "./api";

/** "20 หน้า แบ่งได้ 4 เรื่อง" · ข้อความพิมพ์เองไม่โชว์เลขหน้า (หน้าจำลอง) */
export function sizeLine(d: Pick<DocListItem, "sourceType" | "pageCount" | "topicCount">): string {
  const topics = `แบ่งได้ ${d.topicCount} เรื่อง`;
  return d.sourceType === "text" ? `พิมพ์เอง ${topics}` : `${d.pageCount} หน้า ${topics}`;
}

type ChipSpec = { color?: ChipColor; text: string };

/** ป้ายสถานะของเอกสาร: สรุป · คะแนน / ข้อสอบที่ยังไม่ส่ง · "ยังไม่ได้ใช้" */
export function statusChips(d: DocListItem): ChipSpec[] {
  const out: ChipSpec[] = [];
  if (d.summaryState === "done") out.push({ color: "sun", text: "สรุปแล้ว" });
  else if (d.summaryState === "running") out.push({ color: "sun", text: "กำลังสรุป" });
  else if (d.summaryState === "error") out.push({ color: "bad", text: "สรุปไม่สำเร็จ" });

  const q = d.quizStats;
  if (q.submitCount > 0 && q.lastScore != null && q.lastTotal != null) {
    out.push({ color: "pink", text: `คะแนนล่าสุด ${q.lastScore}/${q.lastTotal}` });
  } else if (q.questionCount > 0) {
    out.push({ color: "pink", text: `ข้อสอบ ${q.questionCount} ข้อ ยังไม่ส่ง` });
  }

  if (!out.length && d.status === "draft") out.push({ text: "ยังไม่ได้ใช้" });
  return out;
}

export function StatusChips({ doc }: { doc: DocListItem }) {
  return (
    <>
      {statusChips(doc).map((c) => <Chip key={c.text} color={c.color}>{c.text}</Chip>)}
    </>
  );
}

/** ไอคอนไฟล์: "PDF" หรือ "ข้อความ" (พิมพ์เอง) */
export function FileBadge({ type }: { type: DocListItem["sourceType"] }) {
  return (
    <span
      className="w-13 h-14 grid place-items-center text-center leading-[1.1] font-head font-semibold text-[.78rem] bg-white border-2 border-line rounded-sm rounded-tr-2xl"
      aria-hidden="true"
    >
      {type === "text" ? <>ข้อ<br />ความ</> : "PDF"}
    </span>
  );
}
