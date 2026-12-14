"use client";
// แท็บถาม-ตอบ (02 §5.8) · หัวเอกสาร + แท็บมาจาก DocShell หน้านี้ทำแค่เนื้อในแท็บ
// - บทสนทนา เก่าบน ใหม่ล่าง · คำตอบเป็น markdown (AnswerText) · ป้าย "ที่มา หน้า 4" · ตอบไม่พบ = ป้ายเส้นประ ไม่มีเลขหน้า
// - ช่องถามติดล่างจอ · Enter ส่ง (Shift+Enter ขึ้นบรรทัด) · ปุ่มปิดตอนช่องว่าง / ยาวเกิน / กำลังรอ (หลังบ้านไม่กันถามซ้อน)
// - สภาพ: กำลังโหลด · โหลดไม่สำเร็จ + ลองใหม่ · ว่าง · กำลังรอคำตอบ (จุดสามจุด · เกิน 8 วิ บอกว่าอาจนานขึ้น)
//         · ตอบไม่สำเร็จ (เหตุตาม detail.code · คำถามกลับไปอยู่ในช่องพิมพ์ + ปุ่ม "ถามอีกครั้ง")
// - สถานะการถามเก็บใน react-query (mutationKey) ไม่ใช่ในหน้า → ถามแล้วสลับไปแท็บอื่น กลับมายังเห็น "กำลังหาคำตอบ" และปุ่มยังปิด
//   คำตอบที่มาถึงตอนอยู่แท็บอื่นก็ต่อท้ายบทสนทนาให้เอง
import { useMutation, useMutationState, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { errorCode } from "@/shared/api/client";
import { errorText } from "@/shared/api/errors";
import { Button } from "@/shared/ui/Button";
import { Chip } from "@/shared/ui/Chip";
import { Icon } from "@/shared/ui/Icon";
import { FieldError } from "@/shared/ui/Notice";
import { Skeleton } from "@/shared/ui/Skeleton";
import { EmptyState, ErrorState, Tag, useElapsed } from "@/shared/ui/StatusBox";
import { patchCover, type DocCover, docKeys } from "@/features/documents/api";
import { askQa, isBareNotFound, isNotFound, qaKeys, QUESTION_MAX, SLOW_AFTER_MS, useQa, type QaItem } from "./api";
import { AnswerText } from "./AnswerText";

// เหตุที่ตอบไม่สำเร็จ (ต่อท้ายด้วย "คำถามนี้ยังไม่ถูกบันทึก")
const ASK_ERROR: Record<string, string> = {
  ai_failed: "เชื่อมต่อ AI ไม่ได้",
  save_failed: "ตอบได้แล้วแต่บันทึกไม่สำเร็จ",
  question_too_long: `คำถามยาวเกิน ${QUESTION_MAX.toLocaleString("en-US")} ตัวอักษร ตัดให้สั้นลงแล้วถามใหม่`,
  question_empty: "ยังไม่ได้พิมพ์คำถาม",
  document_corrupt: "อ่านเนื้อหาเอกสารไม่ได้ ถามใหม่คงไม่หาย ลองลบแล้วอัปโหลดเอกสารใหม่",
  not_found: "ไม่พบเอกสารนี้แล้ว อาจถูกลบไป",
  network: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ตรวจสอบอินเทอร์เน็ต",
  server: "เซิร์ฟเวอร์ขัดข้อง",
};

/** เหตุที่ถามซ้ำแล้วไม่หาย → ไม่มีปุ่ม "ถามอีกครั้ง" (ต้องแก้คำถาม หรืออัปโหลดใหม่) */
const NO_RETRY = new Set(["question_too_long", "question_empty", "document_corrupt", "not_found"]);

// ฟองข้อความ: ผู้ใช้ขวา (ฟ้าอ่อน) · EduGen ซ้าย (ขาว) · scroll-m เผื่อแถบบน (72px) และช่องถามที่ติดล่างจอ
const BUBBLE = "max-w-[85%] px-4.5 py-3.5 rounded-3xl border-2 scroll-mt-24 scroll-mb-44 max-sm:max-w-[94%]";
const ME = `${BUBBLE} justify-self-end rounded-br-md bg-sky-tint border-sky-dk font-medium whitespace-pre-line [overflow-wrap:anywhere]`;
const BOT = `${BUBBLE} justify-self-start rounded-bl-md bg-white border-line grid gap-2.5 justify-items-start`;
const BOT_BAD = `${BUBBLE} justify-self-start rounded-bl-md bg-bad-tint border-bad grid gap-2.5 justify-items-start`;

export function QaScreen() {
  const { docId } = useParams<{ docId: string }>();
  const qc = useQueryClient();
  const qa = useQa(docId);
  const askKey = ["qa", docId, "ask"];

  const ask = useMutation({
    mutationKey: askKey,
    mutationFn: (question: string) => askQa(docId, question),
    // อยู่ในตัว mutation (ไม่ใช่ตอนกด) → ทำงานแม้ผู้ใช้สลับไปแท็บอื่นระหว่างรอ
    onSuccess: (item) => {
      // โหลดรายการใหม่ระหว่างรอ อาจได้ข้อนี้มาแล้ว → ไม่ต่อซ้ำ
      qc.setQueryData<{ items: QaItem[] }>(qaKeys.one(docId), (d) =>
        d && !d.items.some((x) => x.id === item.id) ? { items: [...d.items, item] } : d);
      const cover = qc.getQueryData<DocCover>(docKeys.one(docId));
      patchCover(qc, docId, { qaCount: (cover?.qaCount ?? 0) + 1, status: "active" });
    },
  });

  // การถามครั้งล่าสุดของเอกสารนี้ (รวมที่เริ่มก่อนสลับแท็บ) · สำเร็จแล้วอยู่ในรายการ ไม่ต้องโชว์แยก
  const runs = useMutationState({
    filters: { mutationKey: askKey },
    select: (m) => ({
      status: m.state.status,
      question: String(m.state.variables ?? ""),
      code: m.state.error ? errorCode(m.state.error) : null,
      at: m.state.submittedAt,
    }),
  });
  const last = runs.at(-1);
  const waiting = last?.status === "pending";
  const failed = last?.status === "error" ? last : null;

  const [text, setText] = useState("");
  const [fresh, setFresh] = useState<string | null>(null); // id ของคำตอบที่เพิ่งมา (เลื่อนขึ้นมา + เลื่อนจอไปหา)
  const box = useRef<HTMLTextAreaElement>(null);
  const tail = useRef<HTMLDivElement>(null);

  const items = qa.data?.items ?? [];
  const count = items.length;
  const tooLong = text.length > QUESTION_MAX;
  const canAsk = text.trim() !== "" && !tooLong && !waiting && !!qa.data;

  function send(question: string) {
    if (waiting) return;
    setText("");
    setFresh(null);
    // ปุ่มถามถูกปิดระหว่างรอ ถ้ากดด้วยเมาส์โฟกัสจะหลุด → คืนโฟกัสให้ช่องพิมพ์ พิมพ์ข้อต่อไปได้เลย
    box.current?.focus();
    ask.mutate(question, {
      // ตอบไม่สำเร็จ = ไม่มีอะไรถูกบันทึก → เอาคำถามกลับไปไว้ในช่องพิมพ์ (ถ้าผู้ใช้ยังไม่ได้พิมพ์ข้อใหม่)
      onError: () => setText((t) => (t === "" ? question : t)),
      onSuccess: (item) => setFresh(item.id),
    });
    // ฟองคำถาม + จุดสามจุดขึ้นแล้ว เลื่อนจอให้เห็น
    window.setTimeout(() => tail.current?.scrollIntoView({ block: "nearest" }), 0);
  }

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
    e.preventDefault();
    if (canAsk) send(text.trim());
  }

  // คำตอบใหม่มาแล้ว: เลื่อนให้หัวคำถามข้อนั้นอยู่บนจอ (คำตอบยาวจะได้อ่านจากต้น)
  useEffect(() => {
    if (!fresh) return;
    document.getElementById(`qa-${fresh}`)?.scrollIntoView({ block: "start" });
  }, [fresh, count]);

  if (qa.isPending) {
    return (
      <div className="grid gap-4.5" aria-busy="true" aria-label="กำลังโหลดบทสนทนา">
        <Skeleton height={56} width="45%" className="justify-self-end rounded-3xl" />
        <Skeleton height={120} width="75%" className="rounded-3xl" />
        <Skeleton height={56} width="35%" className="justify-self-end rounded-3xl" />
        <Skeleton height={90} width="65%" className="rounded-3xl" />
      </div>
    );
  }

  if (qa.isError && !qa.data) {
    return (
      <ErrorState tag="โหลดถาม-ตอบไม่สำเร็จ" title="เปิดบทสนทนาของเอกสารนี้ไม่ได้ตอนนี้"
        actions={<Button tone="sky" onClick={() => void qa.refetch()}><Icon name="retry" />ลองใหม่</Button>}>
        <p>คำถามและคำตอบที่เคยถามยังอยู่ครบ แค่ดึงมาไม่สำเร็จ · {errorText(qa.error)}</p>
      </ErrorState>
    );
  }

  const showEmpty = count === 0 && !waiting && !failed;

  return (
    <div>
      {showEmpty && (
        <EmptyState tint="sky" icon="qa" title="ยังไม่มีคำถาม">
          <p>ถามอะไรก็ได้เกี่ยวกับเอกสารนี้ EduGen ตอบจากเนื้อหาในเอกสาร และบอกหน้าที่มาให้ด้วย</p>
        </EmptyState>
      )}

      <div role="log" aria-label="บทสนทนาถาม-ตอบ" className="grid gap-4.5 pb-7">
        {items.map((it) => <Pair key={it.id} item={it} fresh={it.id === fresh} />)}

        {waiting && last && (
          <>
            <div className={`${ME} animate-rise`}>{last.question}</div>
            <Thinking since={last.at} />
          </>
        )}

        {failed && (
          <>
            <div className={ME}>{failed.question}</div>
            <div className={BOT_BAD} role="alert">
              <Tag icon="alert" className="text-bad">ตอบไม่สำเร็จ</Tag>
              <p>{errorText(failed.code, ASK_ERROR)} คำถามนี้ยังไม่ถูกบันทึก</p>
              {!NO_RETRY.has(failed.code ?? "") && (
                <Button size="sm" tone="sky" onClick={() => send(failed.question)} disabled={waiting}>
                  <Icon name="retry" size={20} />ถามอีกครั้ง
                </Button>
              )}
            </div>
          </>
        )}
        <div ref={tail} className="scroll-mb-44" />
      </div>

      <form
        className="sticky bottom-0 z-10 bg-white border-t-2 border-soft pt-4 pb-4.5"
        onSubmit={(e) => { e.preventDefault(); if (canAsk) send(text.trim()); }}
      >
        <div className="flex gap-3 items-end">
          <label htmlFor="qa-question" className="sr-only">คำถามเกี่ยวกับเอกสารนี้</label>
          <textarea
            id="qa-question"
            ref={box}
            rows={1}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKey}
            placeholder="ถามเกี่ยวกับเอกสารนี้"
            aria-invalid={tooLong || undefined}
            aria-describedby="qa-hint"
            className={
              "flex-1 min-h-15.5 max-h-48 px-4 py-3 bg-white border-2 rounded-2xl text-md resize-none [field-sizing:content] " +
              (tooLong ? "border-bad" : "border-line focus:border-sky-dk")
            }
          />
          <Button tone="sky" size="lg" type="submit" disabled={!canAsk}>ถาม</Button>
        </div>
        {tooLong && (
          <FieldError className="mt-2">
            คำถามยาวเกิน {QUESTION_MAX.toLocaleString("en-US")} ตัวอักษร (ตอนนี้ {text.length.toLocaleString("en-US")}) ตัดให้สั้นลงก่อนถาม
          </FieldError>
        )}
        <p id="qa-hint" className="mt-2 text-ink2 text-sm">EduGen จำคำถามก่อนหน้าได้ 5 ข้อ ถามต่อเนื่องได้เลย</p>
      </form>
    </div>
  );
}

/** หัวฟองของ EduGen: ไอคอนในกล่องฟ้า + ชื่อ */
function Who() {
  return (
    <span className="flex items-center gap-2 font-head font-medium text-sm">
      <span className="size-7 rounded-sm grid place-items-center bg-sky border-2 border-sky-dk" aria-hidden="true">
        <Icon name="qa" size={16} />
      </span>
      EduGen
    </span>
  );
}

/** คำถาม 1 ข้อ + คำตอบ · fresh = เพิ่งได้คำตอบ (ฟองคำตอบเลื่อนขึ้นมา) */
function Pair({ item, fresh }: { item: QaItem; fresh: boolean }) {
  const notFound = isNotFound(item.answer);
  return (
    <>
      <div id={`qa-${item.id}`} className={ME}>{item.question}</div>
      <div className={fresh ? `${BOT} animate-rise` : BOT}>
        <Who />
        {notFound && (
          <span className="inline-flex items-center gap-1.5 pl-2 pr-3 py-0.5 border-2 border-dashed border-ink rounded-full font-head font-medium">
            <Icon name="find" size={20} />ไม่พบในเอกสาร
          </span>
        )}
        {!isBareNotFound(item.answer) && <AnswerText text={item.answer} />}
        {notFound && <p className="text-ink2">ลองถามเรื่องที่อยู่ในเอกสารนี้ หรือเปลี่ยนคำถามให้ตรงกับเนื้อหามากขึ้น</p>}
        {item.source && !notFound && <Chip color="sky" wrap>ที่มา {item.source}</Chip>}
      </div>
    </>
  );
}

/** ฟองรอคำตอบ: จุดสามจุดกระโดด · รอเกิน 8 วิ บอกว่าอาจนานขึ้น */
function Thinking({ since }: { since: number | undefined }) {
  const sec = useElapsed(since ?? null);
  return (
    <div className={`${BOT} animate-rise`} aria-live="polite">
      <Who />
      <p className="flex items-center gap-2.5">
        <span className="inline-flex gap-1.5" aria-hidden="true">
          <i className="size-2.5 rounded-full bg-sky-dk animate-hop" />
          <i className="size-2.5 rounded-full bg-sky-dk animate-hop [animation-delay:.15s]" />
          <i className="size-2.5 rounded-full bg-sky-dk animate-hop [animation-delay:.3s]" />
        </span>
        กำลังหาคำตอบในเอกสาร
      </p>
      {sec * 1000 >= SLOW_AFTER_MS && (
        <p className="text-ink2">คำถามนี้มีหลายประเด็น อาจใช้เวลานานขึ้นอีกสักครู่</p>
      )}
    </div>
  );
}
