"use client";
// กราฟแท่ง "ประวัติคะแนน" (05-plan07 ข้อ 6.1) · 1 แท่ง = การส่ง 1 ครั้ง สูงตาม score/total (คะแนนรวมแบบเดิม)
// - ใต้แท่ง 3 บรรทัด: ครั้งที่ N / ทำทั้งชุด หรือ +N ข้อ / คะแนน
// - แท่ง "ทำทั้งชุด" สีชมพูเข้ม · "+N ข้อ" ชมพูกลาง · การส่งก่อนมีป้าย (ไม่มี kind) สีเทา ไม่มีคำกำกับ
//   สีคู่นี้ผ่านตัวตรวจของ skill dataviz (คนตาบอดสีแยกได้ · ตัดกับพื้นขาวเกิน 3:1) และมีคำเขียนกำกับเสมอ
// - ส่งหลายครั้งจนล้นความกว้าง = เลื่อนซ้ายขวาได้ เปิดมาที่ครั้งล่าสุด
// - วาดด้วย div ไม่เพิ่มไลบรารี
import { useEffect, useRef } from "react";
import { whenShort } from "@/shared/format";
import type { QuizSubmit } from "./api";

/** ความสูงพื้นที่แท่ง (px) · ทั้งกราฟรวมป้ายใต้แท่งราว 150px */
const PLOT_H = 88;

const BAR = {
  full: "bg-pink-dk",
  add: "bg-[#E066B5]",
  none: "bg-line",
} as const;

function kindOf(s: QuizSubmit): keyof typeof BAR {
  return s.kind === "full" ? "full" : s.kind === "add" ? "add" : "none";
}

/** "ทำทั้งชุด" · "+2 ข้อ" · การส่งเก่า = "" */
function tagOf(s: QuizSubmit): string {
  if (s.kind === "full") return "ทำทั้งชุด";
  if (s.kind === "add") return `+${s.added ?? 0} ข้อ`;
  return "";
}

export function ScoreChart({ submits }: { submits: QuizSubmit[] }) {
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollLeft = el.scrollWidth;
  }, [submits.length]);

  const both = submits.some((s) => s.kind === "full") && submits.some((s) => s.kind === "add");
  const summary = submits
    .map((s) => `ครั้งที่ ${s.no}${tagOf(s) ? ` ${tagOf(s)}` : ""} ได้ ${s.score} จาก ${s.total}`)
    .join(" · ");

  return (
    <section aria-labelledby="score-chart-title" className="grid gap-2.5">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
        <h2 id="score-chart-title" className="text-2xl">ประวัติคะแนน</h2>
        {both && (
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink2" aria-hidden="true">
            <li className="inline-flex items-center gap-1.5"><span className={`size-3 rounded-[2px] ${BAR.full}`} />ทำทั้งชุด</li>
            <li className="inline-flex items-center gap-1.5"><span className={`size-3 rounded-[2px] ${BAR.add}`} />เพิ่มข้อ</li>
          </ul>
        )}
      </div>

      <div
        ref={scroller} tabIndex={0}
        className="overflow-x-auto pb-1 rounded-sm focus-visible:outline-3 focus-visible:outline-ink focus-visible:outline-offset-2"
      >
        {/* pt-2.5 = เว้นให้ป้าย "100%" ที่ยื่นเหนือเส้นบนสุด (กล่องเลื่อนตัดส่วนที่ล้นทิ้ง) */}
        <div role="img" aria-label={`ประวัติคะแนน ${summary}`} className="inline-flex min-w-full pt-2.5">
          {/* แกนซ้าย: 100% กับ 50% (เส้นบางสีจาง) */}
          <div className="relative w-12 shrink-0 text-xs text-ink2 tabular-nums" style={{ height: PLOT_H }} aria-hidden="true">
            <span className="absolute right-1.5 top-0 -translate-y-1/2">100%</span>
            <span className="absolute right-1.5 top-1/2 -translate-y-1/2">50%</span>
          </div>
          {submits.map((s) => {
            const pct = s.total > 0 ? s.score / s.total : 0;
            const when = whenShort(s.at);
            const tag = tagOf(s);
            return (
              <div
                key={s.no}
                title={`ครั้งที่ ${s.no}${tag ? ` · ${tag}` : ""} · ได้ ${s.score}/${s.total} (${Math.round(pct * 100)}%)${when ? ` · ${when}` : ""}`}
                className="group w-18 shrink-0 grid justify-items-center"
              >
                <div className="relative w-full flex items-end justify-center border-b-2 border-line" style={{ height: PLOT_H }}>
                  <span className="absolute inset-x-0 top-0 border-t border-soft" aria-hidden="true" />
                  <span className="absolute inset-x-0 top-1/2 border-t border-soft" aria-hidden="true" />
                  <span
                    className={`relative w-6 rounded-t-[4px] transition-[filter] group-hover:brightness-110 ${BAR[kindOf(s)]}`}
                    style={{ height: `${pct * 100}%` }}
                  />
                </div>
                <p className="mt-1.5 grid text-sm text-center leading-snug" aria-hidden="true">
                  <span className="font-head font-medium">ครั้งที่ {s.no}</span>
                  <span className="text-ink2">{tag || " "}</span>
                  <span className="font-semibold tabular-nums">{s.score}/{s.total}</span>
                </p>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
