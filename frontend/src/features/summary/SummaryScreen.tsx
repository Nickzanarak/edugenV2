"use client";
// แท็บสรุป (02 §5.6) · หัวเอกสาร + แท็บมาจาก DocShell แล้ว หน้านี้ทำแค่เนื้อในแท็บ
// สภาพ: กำลังโหลด · โหลดไม่สำเร็จ · ยังไม่สรุป · กำลังสรุป (ถามซ้ำเอง) · สรุปไม่สำเร็จ · สรุปแล้ว
// สรุปครั้งเดียวต่อเอกสาร (หลังบ้านกันเอง) · กดลองใหม่หลังพัง = ทำต่อเฉพาะส่วนที่ค้าง
import { useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { errorText } from "@/shared/api/errors";
import { Button, ButtonLink, BTN_ROW } from "@/shared/ui/Button";
import { Chip } from "@/shared/ui/Chip";
import { Icon } from "@/shared/ui/Icon";
import { Mark } from "@/shared/ui/Mark";
import { FieldError, WarnLine } from "@/shared/ui/Notice";
import { Skeleton } from "@/shared/ui/Skeleton";
import { EmptyState, ErrorState, RunningState, type StepItem } from "@/shared/ui/StatusBox";
import { patchCover, useDocument, type DocCover, type SummaryState } from "@/features/documents/api";
import { useStartSummary, useSummary, type DocSummary, type SummarySection } from "./api";

// เหตุที่สรุปไม่สำเร็จ ตาม job.errorCode (02 §5.6) · ไม่มีในตาราง = "เกิดข้อผิดพลาด"
const JOB_REASON: Record<string, string> = {
  ai_failed: "เชื่อมต่อ AI ไม่สำเร็จ",
  job_timeout: "ทำนานเกิน 10 นาที",
  save_failed: "บันทึกผลสรุปไม่สำเร็จ",
  document_corrupt: "อ่านเนื้อหาเอกสารไม่ได้",
  not_found: "ไม่พบเอกสารนี้แล้ว",
};

// error ของคำขอ (กดสรุป / โหลดสรุป)
const REQUEST_ERROR: Record<string, string> = {
  network: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ตรวจสอบอินเทอร์เน็ตแล้วกดใหม่",
  server: "เซิร์ฟเวอร์ขัดข้อง กดใหม่อีกครั้ง",
};

/** ป้ายสรุปบนปกที่ควรเป็น ตามสถานะงานจริง */
function stateOf(s: DocSummary): SummaryState {
  return s.job?.status ?? "none";
}

export function SummaryScreen() {
  const { docId } = useParams<{ docId: string }>();
  const qc = useQueryClient();
  const cover = useDocument(docId);
  const summary = useSummary(docId);
  const start = useStartSummary(docId);

  // ป้าย "สรุปแล้ว / กำลังสรุป" ใต้แท็บและในรายการ ต้องตรงกับสถานะงานจริง
  // (กดสรุป · สรุปเสร็จระหว่างเปิดหน้า · เสร็จตอนปิดหน้าไปแล้วกลับมาเปิด) → แก้ปกที่จำไว้ ไม่ยิง API เพิ่ม
  const want = summary.data ? stateOf(summary.data) : null;
  const have = cover.data?.summaryState;
  useEffect(() => {
    if (!want || !have || want === have) return;
    patchCover(qc, docId, want === "done" ? { summaryState: want, status: "active" } : { summaryState: want });
  }, [want, have, qc, docId]);

  if (summary.isPending) {
    return (
      <div className="grid gap-4" aria-busy="true" aria-label="กำลังโหลดสรุป">
        <Skeleton height={34} width="30%" />
        <Skeleton height={120} />
        <Skeleton height={34} width="35%" className="mt-5" />
        <Skeleton height={90} />
      </div>
    );
  }

  if (summary.isError && !summary.data) {
    return (
      <ErrorState tag="โหลดสรุปไม่สำเร็จ" title="เปิดสรุปของเอกสารนี้ไม่ได้ตอนนี้"
        actions={<Button tone="sun" onClick={() => void summary.refetch()}><Icon name="retry" />ลองใหม่</Button>}>
        <p>{errorText(summary.error, REQUEST_ERROR)}</p>
      </ErrorState>
    );
  }

  const data = summary.data;
  const job = data.job;
  const doc = cover.data;
  const startError = start.isError ? <FieldError>{errorText(start.error, REQUEST_ERROR)}</FieldError> : null;

  if (!job) {
    return (
      <EmptyState tint="sun" icon="sum" title="ยังไม่ได้สรุปเอกสารนี้"
        action={
          <div className="grid gap-3 justify-items-start">
            <Button tone="sun" size="lg" disabled={start.isPending} onClick={() => start.mutate()}>
              {start.isPending ? "กำลังเริ่มสรุป…" : "สรุปเอกสารนี้"}
            </Button>
            {startError}
          </div>
        }>
        <p>{introLine(doc)}</p>
        <p className="text-ink2 text-sm">แต่ละเอกสารสรุปได้ครั้งเดียว สรุปแล้วเก็บไว้ดูได้ตลอด</p>
      </EmptyState>
    );
  }

  if (job.status === "running") {
    return (
      <RunningState label="กำลังสรุป" startedAt={job.startedAt} title="EduGen กำลังอ่านเอกสารของคุณ" color="sun"
        steps={runSteps(job.step, doc)}>
        {summary.isError && <WarnLine>เช็กสถานะไม่สำเร็จชั่วคราว ระบบจะลองใหม่เอง</WarnLine>}
        <p className="text-ink2">ไปทำอย่างอื่นหรือปิดหน้านี้ได้ งานยังทำต่อ กลับมาดูที่หน้าสรุปได้เลย</p>
      </RunningState>
    );
  }

  if (job.status === "error") {
    const code = job.errorCode ?? "";
    const corrupt = code === "document_corrupt";
    return (
      <ErrorState tag="สรุปไม่สำเร็จ" title={JOB_REASON[code] ?? "เกิดข้อผิดพลาด"}
        actions={
          <>
            <Button tone="sun" disabled={start.isPending} onClick={() => start.mutate()}>
              <Icon name="retry" />{start.isPending ? "กำลังเริ่มใหม่…" : "ลองสรุปใหม่"}
            </Button>
            {corrupt && <ButtonLink href="/">อัปโหลดใหม่</ButtonLink>}
          </>
        }>
        <p>
          {corrupt
            ? "ลองใหม่คงไม่หาย ลองลบเอกสารนี้แล้วอัปโหลดไฟล์เดิมอีกครั้ง"
            : "ยังไม่เสียสิทธิ์สรุปของเอกสารนี้ กดลองใหม่ได้เลย ส่วนที่อ่านเสร็จแล้วไม่ต้องทำซ้ำ"}
        </p>
        {startError}
      </ErrorState>
    );
  }

  return <SummaryDone data={data} doc={doc} docId={docId} />;
}

/** คำอธิบายตอนยังไม่สรุป (02 §5.6) · ข้อความพิมพ์เองไม่มีเลขหน้า */
function introLine(doc: DocCover | undefined): string {
  const read = doc && doc.topicCount > 1 ? `อ่านทั้ง ${doc.topicCount} เรื่อง` : "อ่านทั้งเอกสาร";
  const topics = doc?.sourceType === "text" ? "และหัวข้อ" : "และหัวข้อพร้อมเลขหน้า";
  return `EduGen จะ${read} แล้วสรุปเป็นภาพรวม ประเด็นสำคัญ ${topics} ใช้เวลาประมาณ 1 นาที`;
}

/**
 * ขั้นตอนตอนกำลังสรุป: map "อ่านทั้ง N เรื่อง" → reduce "รวมเป็นสรุปเดียว" (02 §5.6)
 * เอกสารก้อนเดียวไม่มีขั้น (หลังบ้านไม่ส่ง step) = ไม่โชว์รายการขั้น มีแค่ "กำลังสรุป" + วินาที
 */
function runSteps(step: string | null, doc: DocCover | undefined): StepItem[] | undefined {
  const multi = (doc?.chunking?.chunkCount ?? 0) > 1;
  if (!step && !multi) return undefined;
  const reduce = step === "reduce";
  const read = doc && doc.topicCount > 1 ? `อ่านทั้ง ${doc.topicCount} เรื่อง` : "อ่านทีละส่วน";
  return [
    { key: "map", label: read, state: reduce ? "done" : "now" },
    { key: "reduce", label: "รวมเป็นสรุปเดียว", state: reduce ? "now" : "wait" },
  ];
}

// ---------------------------------------------------------------- สรุปแล้ว

const H2 = "mb-3";
const GAP = "mt-9.5";

function SummaryDone({ data, doc, docId }: { data: DocSummary; doc: DocCover | undefined; docId: string }) {
  const showPages = doc?.sourceType !== "text";
  const [open, setOpen] = useState<boolean[]>(() => data.sections.map(() => false));
  const allOpen = open.length > 0 && open.every(Boolean);
  const qCount = doc?.quizStats.questionCount ?? 0;

  return (
    <div>
      <section>
        <h2 className={H2}>ภาพรวม</h2>
        <p className="text-xl leading-[1.9]">
          {markOverview(data.overview, data.sections).map((part, i) =>
            part.mark ? <Mark key={i} delay={300 + part.order * 500}>{part.text}</Mark> : <span key={i}>{part.text}</span>,
          )}
        </p>
      </section>

      {data.keyPoints.length > 0 && (
        <section className={GAP}>
          <h2 className={H2}>ประเด็นสำคัญ</h2>
          <ul className="grid gap-3">
            {data.keyPoints.map((k, i) => (
              <li key={i} className="grid grid-cols-[34px_1fr] gap-3 items-start">
                <span className="size-7.5 mt-0.5 rounded-sm bg-sun border-2 border-sun-dk grid place-items-center" aria-hidden="true">
                  <Icon name="check" size={18} stroke={3} />
                </span>
                <span>{k}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {data.sections.length > 0 && (
        <section className={GAP}>
          <h2 className={H2}>หัวข้อ {data.sections.length} เรื่อง</h2>
          <div className="flex flex-wrap justify-between items-center gap-3 mb-2.5">
            <p className="text-ink2 text-sm">กดที่หัวข้อเพื่อดูรายละเอียด</p>
            <Button size="sm" aria-expanded={allOpen} onClick={() => setOpen(data.sections.map(() => !allOpen))}>
              <Icon name="down" size={20} className={allOpen ? "rotate-180" : undefined} />
              {allOpen ? "ปิดทุกหัวข้อ" : "เปิดทุกหัวข้อ"}
            </Button>
          </div>
          <div className="border-t-2 border-soft">
            {data.sections.map((s, i) => (
              <Topic key={i} n={i + 1} section={s} showPages={showPages} open={open[i] ?? false}
                onToggle={(v) => setOpen((o) => o.map((x, j) => (j === i ? v : x)))} />
            ))}
          </div>
        </section>
      )}

      {data.dataPoints.length > 0 && (
        <section className={GAP}>
          <h2 className={H2}>ตัวเลขสำคัญ</h2>
          <table className="w-full border-collapse">
            <tbody>
              {data.dataPoints.map((p, i) => (
                <tr key={i}>
                  <td className="py-2.5 px-1.5 border-b-2 border-soft">{p.label}</td>
                  <td className="py-2.5 px-1.5 border-b-2 border-soft text-right font-head font-medium text-xl">
                    <span className="[overflow-wrap:anywhere]">{p.value}</span>
                    {p.unit && <small className="font-body font-medium text-sm text-ink2"> {p.unit}</small>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="mt-11 flex flex-wrap items-center justify-between gap-5 px-7 py-6 rounded-4xl bg-pink-tint border-2 border-pink-dk max-sm:px-5">
        <div>
          <b className="block font-head font-medium text-[1.25rem]">อ่านจบแล้ว ลองทำข้อสอบดูไหม</b>
          <span className="text-ink2">{qCount > 0 ? `เอกสารนี้มีข้อสอบ ${qCount} ข้อ` : "สร้างข้อสอบจากเอกสารนี้ได้เลย"}</span>
        </div>
        <div className={BTN_ROW}>
          <ButtonLink tone="pink" size="lg" href={`/docs/${docId}/quiz`}>{qCount > 0 ? "ไปทำข้อสอบ" : "ไปสร้างข้อสอบ"}</ButtonLink>
        </div>
      </section>
    </div>
  );
}

/** "หน้า 5" / "หน้า 1–6" · AI ไม่ใส่หน้า = ไม่มีป้าย */
function pageLabel(s: SummarySection): string | null {
  if (s.start == null) return null;
  return s.end == null || s.end === s.start ? `หน้า ${s.start}` : `หน้า ${s.start}–${s.end}`;
}

/** หัวข้อพับได้ 1 เรื่อง: กดทั้งแถว (หรือ Enter / Space) เพื่อเปิด/ปิด · เลขกลมเป็นสีเหลืองตอนเปิด */
function Topic({ n, section, showPages, open, onToggle }: {
  n: number; section: SummarySection; showPages: boolean; open: boolean; onToggle: (open: boolean) => void;
}) {
  const pages = showPages ? pageLabel(section) : null;
  return (
    <details className="group border-b-2 border-soft" open={open} onToggle={(e) => onToggle(e.currentTarget.open)}>
      <summary
        className={
          "list-none [&::-webkit-details-marker]:hidden grid grid-cols-[40px_1fr_auto_28px] gap-3.5 items-center " +
          "py-3.5 px-1.5 rounded-md cursor-pointer font-head font-medium text-[1.12rem] hover:bg-wash " +
          "max-sm:grid-cols-[34px_1fr_28px] max-sm:gap-2.5"
        }
      >
        <span className="size-9.5 rounded-full border-2 border-sun-dk bg-sun-tint grid place-items-center text-base group-open:bg-sun max-sm:size-8.5">
          {n}
        </span>
        <span className="[overflow-wrap:anywhere]">{section.title}</span>
        {pages ? <span className="max-sm:hidden"><Chip>{pages}</Chip></span> : <span className="max-sm:hidden" />}
        <Icon name="down" className="transition-transform duration-200 group-open:rotate-180" />
      </summary>
      <div className="grid gap-2 pl-15 pr-1.5 pb-4.5 max-sm:pl-1.5">
        {pages && <span className="hidden max-sm:block"><Chip>{pages}</Chip></span>}
        <p className="whitespace-pre-line">{section.summary}</p>
      </div>
    </details>
  );
}

type Part = { text: string; mark: boolean; order: number };

/**
 * ขีดปากกาคำสำคัญในภาพรวม (02 §4.5) · หลังบ้านไม่ได้บอกว่าคำไหนสำคัญ (ภาพรวมเป็นข้อความธรรมดา ไม่แตะ prompt)
 * จึงเลือกเอง: ชื่อหัวข้อที่อยู่ในภาพรวมตรงตัว (ไม่เกิน 2 คำ ตามลำดับที่เจอ)
 * ไม่เจอเลย = ขีดวลีแรกของภาพรวม (ถึงช่องว่างแรก · ภาษาไทยเว้นวรรคระหว่างประโยค) ถ้ายาวพอดี
 */
export function markOverview(overview: string, sections: SummarySection[]): Part[] {
  const text = overview.trim();
  const found: { at: number; len: number }[] = [];
  const titles = [...new Set(sections.map((s) => s.title.trim()).filter((t) => t.length >= 4))];
  for (const t of titles) {
    const at = text.indexOf(t);
    if (at >= 0) found.push({ at, len: t.length });
  }
  found.sort((a, b) => a.at - b.at);
  const picks: { at: number; len: number }[] = [];
  for (const f of found) {
    if (picks.length >= 2) break;
    const last = picks[picks.length - 1];
    if (!last || f.at >= last.at + last.len) picks.push(f);
  }
  if (picks.length === 0) {
    const first = text.search(/\s/);
    const len = first < 0 ? text.length : first;
    if (len >= 8 && len <= 90) picks.push({ at: 0, len });
  }
  const parts: Part[] = [];
  let pos = 0;
  picks.forEach((p, order) => {
    if (p.at > pos) parts.push({ text: text.slice(pos, p.at), mark: false, order: 0 });
    parts.push({ text: text.slice(p.at, p.at + p.len), mark: true, order });
    pos = p.at + p.len;
  });
  if (pos < text.length) parts.push({ text: text.slice(pos), mark: false, order: 0 });
  return parts;
}

