"use client";
// กล่องผลวิเคราะห์จุดอ่อน (05-plan07 ข้อ 4.5) · ข้อมูลคิดที่หลังบ้านตอนกดส่ง (app/quiz/analysis.py)
// - ช่วงที่พลาดโชว์เต็ม (ผู้ใช้ต้องทำต่อ) · ช่วงที่ทำได้ดียุบไว้บรรทัดเดียว กดแล้วกางออก
// - สถานะมีไอคอน + คำเสมอ ไม่ใช้สีอย่างเดียว
// - renderAction = ปุ่มท้ายแถวของช่วงที่พลาด (ปุ่มทบทวน ใส่จากแท็บข้อสอบ)
// - หัวข้อคำใบ้: หลังบ้านเก็บ 3 ตัวแรก หน้าเว็บโชว์แค่ TOPICS_SHOWN ตัว (เจ้าของเคาะ 2026-12-16: 3 ตัวยาวเกินไป)
import type { ReactNode } from "react";
import { Icon } from "@/shared/ui/Icon";
import type { Analysis, AnalysisRange } from "./api";
import { VerdictTag } from "./parts";

/** จำนวนหัวข้อคำใบ้ที่โชว์ต่อช่วง · มีมากกว่านี้ต่อท้ายด้วย ", …" */
export const TOPICS_SHOWN = 2;

export function AnalysisBox({ analysis, renderAction }: {
  analysis: Analysis;
  renderAction?: (r: AnalysisRange) => ReactNode;
}) {
  const weak = analysis.ranges.filter((r) => r.status === "weak");
  const good = analysis.ranges.filter((r) => r.status === "good");

  return (
    <section aria-labelledby="analysis-title"
      className="grid gap-3 px-7 py-5.5 rounded-4xl bg-white border-[2.5px] border-ink shadow-edge-5 max-md:px-5">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 id="analysis-title" className="text-2xl">ผลวิเคราะห์ (ส่งครั้งที่ {analysis.round})</h2>
        <p className="text-sm text-ink2">ช่วงที่ตอบผิดอย่างน้อย 1 ข้อ = พลาด</p>
      </div>

      {weak.length > 0 && (
        <ul className="border-t-2 border-soft" aria-label={`ช่วงที่พลาด ${weak.length} ช่วง`}>
          {weak.map((r) => <RangeRow key={r.chunk} r={r} action={renderAction?.(r)} />)}
        </ul>
      )}

      {good.length > 0 && (
        <details className="group">
          <summary className="inline-flex items-center gap-2 cursor-pointer font-head font-medium select-none list-none [&::-webkit-details-marker]:hidden">
            <Icon name="next" size={20} className="transition-transform group-open:rotate-90" />
            <VerdictTag ok word="ทำได้ดี" />
            {weak.length === 0 ? `ทุกช่วง (${good.length} ช่วง)` : `${good.length} ช่วง`}
            <span className="text-sm text-ink2 font-body font-normal group-open:hidden">กดเพื่อดู</span>
          </summary>
          <ul className="mt-2 border-t-2 border-soft">
            {good.map((r) => <RangeRow key={r.chunk} r={r} />)}
          </ul>
        </details>
      )}
    </section>
  );
}

function RangeRow({ r, action }: { r: AnalysisRange; action?: ReactNode }) {
  const weak = r.status === "weak";
  const topics = r.topics.slice(0, TOPICS_SHOWN);
  const more = r.moreTopics || r.topics.length > TOPICS_SHOWN;
  return (
    <li className="grid grid-cols-[auto_1fr_auto] gap-x-3.5 gap-y-2 items-center py-3 border-b-2 border-soft last:border-b-0 max-md:grid-cols-[auto_1fr]">
      <VerdictTag ok={!weak} word={weak ? "พลาด" : "ทำได้ดี"} />
      <div className="grid gap-0.5 min-w-0">
        <p className="font-head font-medium [overflow-wrap:anywhere]">
          {r.label}
          {topics.length > 0 && (
            <span className="font-body font-normal text-ink2"> · {topics.join(", ")}{more ? ", …" : ""}</span>
          )}
        </p>
        <p className="text-sm">{weak ? `ผิด ${r.wrong} จาก ${r.total} ข้อ` : `ถูกทั้ง ${r.total} ข้อ`}</p>
      </div>
      {action && <div className="justify-self-end max-md:col-span-2 max-md:justify-self-start">{action}</div>}
    </li>
  );
}
