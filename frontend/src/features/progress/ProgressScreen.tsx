"use client";
// ความก้าวหน้า /progress (05-plan07 ข้อ 6.2) · ปุ่มที่ 3 ในเมนูบน
// - การ์ด 3 ช่อง: ทำข้อสอบแล้ว N เล่ม · ถูก x จาก y ข้อ (z%) · รอทบทวน n ช่วง
// - ควรทบทวน (ซ่อนเมื่อว่าง): เล่มที่มีช่วงพลาดค้าง ค้างมากก่อน → [ไปทบทวน] เปิดผลวิเคราะห์ครั้งล่าสุด
// - ทุกเล่มที่ทำข้อสอบแล้ว (ใช้ล่าสุดก่อน): คะแนนล่าสุด + ▲▼ เทียบรอบ "ทำทั้งชุด" 2 ครั้งล่าสุด → [ดูข้อสอบ]
// - สภาพ: กำลังโหลด (แถบเทา) · พัง + ลองใหม่ (ไม่โชว์ "ว่าง" ตอนพัง) · ยังไม่ได้ทำข้อสอบ
// กดชื่อเล่มไม่กางกราฟในหน้านี้ เพราะกราฟรายเล่มอยู่ในแท็บข้อสอบแล้ว (ข้อ 6.2 ปรับจากแผนเพื่อน)
import type { ReactNode } from "react";
import { FileBadge } from "@/features/documents/labels";
import { errorText } from "@/shared/api/errors";
import { whenShort } from "@/shared/format";
import { Button, ButtonLink } from "@/shared/ui/Button";
import { Chip } from "@/shared/ui/Chip";
import { Icon } from "@/shared/ui/Icon";
import { Skeleton } from "@/shared/ui/Skeleton";
import { EmptyState, ErrorState } from "@/shared/ui/StatusBox";
import { percent, useProgress, type NeedReview, type Progress, type ProgressBook, type ProgressTotals, type Trend } from "./api";

export function ProgressScreen() {
  const progress = useProgress();

  let body: ReactNode;
  if (progress.isPending) {
    body = (
      <div className="grid gap-5.5" aria-busy="true" aria-label="กำลังโหลดความก้าวหน้า">
        <div className="grid grid-cols-3 gap-4 max-md:grid-cols-1">
          {[0, 1, 2].map((i) => <Skeleton key={i} height={112} className="rounded-4xl" />)}
        </div>
        {[0, 1, 2].map((i) => <Skeleton key={i} height={68} />)}
      </div>
    );
  } else if (progress.isError && !progress.data) {
    body = (
      <ErrorState tag="โหลดความก้าวหน้าไม่สำเร็จ" title="ดึงคะแนนไม่ได้ตอนนี้"
        actions={<Button tone="blue" onClick={() => void progress.refetch()}><Icon name="retry" />ลองใหม่</Button>}>
        <p>คะแนนและข้อสอบของทุกเล่มยังอยู่ครบ แค่ดึงสรุปไม่สำเร็จ · {errorText(progress.error)}</p>
      </ErrorState>
    );
  } else if (!progress.data.totals.books) {
    body = (
      <EmptyState tint="pink" icon="quiz" title="ยังไม่ได้ทำข้อสอบ"
        action={<ButtonLink tone="blue" href="/docs">ไปที่เอกสารของฉัน<Icon name="next" /></ButtonLink>}>
        <p>เปิดเอกสาร ไปที่แท็บ “ข้อสอบ” ทำแล้วกดส่ง คะแนนและช่วงที่ควรทบทวนจะมาขึ้นที่หน้านี้</p>
      </EmptyState>
    );
  } else {
    body = <Filled data={progress.data} />;
  }

  return (
    <main className="pt-5.5 pb-30">
      <div className="wrap max-w-wide grid gap-5.5">
        <div>
          <h1>ความก้าวหน้า</h1>
          <p className="mt-1 text-ink2">คะแนนล่าสุดของทุกเล่มที่ทำข้อสอบแล้ว และช่วงที่ยังรอทบทวน</p>
        </div>
        {body}
      </div>
    </main>
  );
}

function Filled({ data }: { data: Progress }) {
  return (
    <>
      <Cards totals={data.totals} />
      {data.needReview.length > 0 && <NeedReviewList rows={data.needReview} />}
      <BookList books={data.books} />
    </>
  );
}

// ---------------------------------------------------------------- การ์ด 3 ช่อง

const CARD = "grid gap-0.5 content-start px-6 py-4.5 rounded-4xl border-[2.5px] shadow-edge-5";
const BIG = "font-head font-semibold text-5xl leading-tight";

function Cards({ totals }: { totals: ProgressTotals }) {
  const pct = percent(totals.score, totals.total);
  const clear = totals.pending === 0;
  return (
    <ul className="grid grid-cols-3 gap-4 max-md:grid-cols-1" aria-label="ภาพรวม">
      <li className={`${CARD} bg-sky-tint border-sky-dk shadow-sky-dk`}>
        <span className="font-medium">ทำข้อสอบแล้ว</span>
        <span><b className={BIG}>{totals.books}</b> เล่ม</span>
      </li>
      <li className={`${CARD} bg-pink-tint border-pink-dk shadow-pink-dk`}>
        <span className="font-medium">คะแนนล่าสุดรวมทุกเล่ม</span>
        <span>ถูก <b className={BIG}>{totals.score}</b> จาก {totals.total} ข้อ{pct != null && <> ({pct}%)</>}</span>
      </li>
      <li className={`${CARD} ${clear ? "bg-mint-tint border-mint-dk shadow-mint-dk" : "bg-sun-tint border-sun-dk shadow-sun-dk"}`}>
        <span className="font-medium">รอทบทวน</span>
        <span><b className={BIG}>{totals.pending}</b> ช่วง{clear && " · ไม่มีช่วงค้าง"}</span>
      </li>
    </ul>
  );
}

// ---------------------------------------------------------------- รายการ

// แถว: (ไอคอนไฟล์) · ชื่อ + บรรทัดรอง · ป้าย/คะแนน · ปุ่ม · จอเล็กปุ่มลงไปบรรทัดใหม่
const ROW =
  "grid gap-4 items-center px-1.5 py-3 border-b-2 border-soft " +
  "max-sm:grid-cols-[1fr] max-sm:gap-2 max-sm:justify-items-start";
const NAME = "block font-head font-medium text-lg [overflow-wrap:anywhere]";

function scoreLine(score: number | null, total: number | null): string {
  const pct = percent(score, total);
  return pct == null ? "ยังไม่มีคะแนน" : `ล่าสุด ${pct}% (${score}/${total})`;
}

function NeedReviewList({ rows }: { rows: NeedReview[] }) {
  return (
    <section aria-labelledby="need-review">
      <h2 id="need-review">ควรทบทวน</h2>
      <p className="text-ink2">เล่มที่ส่งครั้งล่าสุดแล้วยังมีช่วงที่พลาด และยังทบทวนไม่เสร็จ</p>
      <ul className="mt-3 border-t-2 border-soft">
        {rows.map((r) => (
          <li key={r.docId} className={`${ROW} grid-cols-[1fr_auto_auto]`}>
            <span className="min-w-0">
              <b className={NAME}>{r.fileName}</b>
              <small className="text-ink2 text-sm">{scoreLine(r.lastScore, r.lastTotal)}</small>
            </span>
            <Chip color="sun">รอทบทวน {r.pending} ช่วง</Chip>
            <ButtonLink tone="pink" size="sm" href={`/docs/${r.docId}/quiz?view=analysis`}>
              <Icon name="retry" size={20} />ไปทบทวน<span className="sr-only"> {r.fileName}</span>
            </ButtonLink>
          </li>
        ))}
      </ul>
    </section>
  );
}

function BookList({ books }: { books: ProgressBook[] }) {
  const anyTrend = books.some((b) => b.trend);
  return (
    <section aria-labelledby="all-books">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 id="all-books">ทุกเล่มที่ทำข้อสอบแล้ว</h2>
        <small className="text-ink2 text-sm">เรียงตามที่ใช้ล่าสุด</small>
      </div>
      <ul className="mt-3 border-t-2 border-soft">
        {books.map((b) => (
          <li key={b.docId} className={`${ROW} grid-cols-[56px_1fr_auto_auto]`}>
            <span className="max-sm:hidden"><FileBadge type={b.sourceType} /></span>
            <span className="min-w-0">
              <b className={NAME}>{b.fileName}</b>
              <small className="text-ink2 text-sm">
                ส่ง {b.submitCount} ครั้ง{b.updatedAt && <> · ใช้ล่าสุด {whenShort(b.updatedAt)}</>}
              </small>
            </span>
            <span className="inline-flex items-center gap-2 font-medium whitespace-nowrap">
              {scoreLine(b.lastScore, b.lastTotal)}<TrendMark trend={b.trend} />
            </span>
            <ButtonLink size="sm" href={`/docs/${b.docId}/quiz`}>
              ดูข้อสอบ<span className="sr-only"> {b.fileName}</span><Icon name="next" size={20} />
            </ButtonLink>
          </li>
        ))}
      </ul>
      {anyTrend && (
        <p className="mt-2.5 text-ink2 text-sm">▲ ดีขึ้น · ▼ ลดลง เทียบคะแนนรอบ “ทำทั้งชุด” ล่าสุดกับรอบก่อนหน้า (รอบที่เพิ่มข้อไม่นับ)</p>
      )}
    </section>
  );
}

/** ▲▼ สีเป็นแค่ตัวช่วย รูปลูกศรบอกทิศ · โปรแกรมอ่านจอได้ยินเป็นคำ */
function TrendMark({ trend }: { trend: Trend }) {
  if (!trend) return null;
  const up = trend === "up";
  const words = up ? "ดีขึ้นจากรอบทำทั้งชุดก่อนหน้า" : "ลดลงจากรอบทำทั้งชุดก่อนหน้า";
  return (
    <span className={`font-semibold ${up ? "text-good" : "text-bad"}`} title={words}>
      <span aria-hidden="true">{up ? "▲" : "▼"}</span>
      <span className="sr-only">{words}</span>
    </span>
  );
}
