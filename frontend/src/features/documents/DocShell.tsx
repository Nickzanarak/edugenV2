"use client";
// หัวเอกสาร + 4 แท็บ ใช้ร่วมกันทุกหน้าของเอกสาร (02 §5.5)
// - ลิงก์ "เอกสารของฉัน" · ชื่อ · ป้าย "PDF 20 หน้า" "แบ่งได้ 4 เรื่อง" "อัปโหลด 8 ธ.ค. 2569"
// - แท็บ สรุป / ข้อสอบ / ถาม-ตอบ / โน้ต + บรรทัดสถานะสั้นจากปกแฟ้ม (summaryState · quizStats · qaCount · hasNote)
// - รูปบางหน้าอ่านไม่สำเร็จ (visionFailedPages) = บรรทัดเตือน ไม่ใช่กล่องพัง (เอกสารใช้งานได้)
// - สภาพ: กำลังโหลด (แถบเทา) · ไม่พบเอกสาร (ลบแล้ว / ไม่ใช่ของผู้ใช้คนนี้) · โหลดไม่สำเร็จ + ลองใหม่
// อยู่ใน layout จึงไม่โหลดซ้ำตอนสลับแท็บ
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { getQuiz, quizKeys, type DocQuiz } from "@/features/quiz/api";
import { errorCode } from "@/shared/api/client";
import { errorText } from "@/shared/api/errors";
import { POLL_MS } from "@/shared/api/job";
import { thaiDate } from "@/shared/format";
import { Button, ButtonLink } from "@/shared/ui/Button";
import { Chip } from "@/shared/ui/Chip";
import { Icon, type IconName } from "@/shared/ui/Icon";
import { Skeleton } from "@/shared/ui/Skeleton";
import { WarnLine } from "@/shared/ui/Notice";
import { EmptyState, ErrorState } from "@/shared/ui/StatusBox";
import { useDocument, type DocCover } from "./api";

export type TabKey = "summary" | "quiz" | "qa" | "note";

// สีของแต่ละแท็บ · tab = ตอนเปิดอยู่ (aria-current) แท็บทั้งก้อนเป็นสีเครื่องมือ · ic = กล่องไอคอน
// status: บรรทัดสถานะใต้ชื่อแท็บ · quiz = ข้อสอบที่แท็บข้อสอบโหลดไว้แล้ว (ยังไม่เคยเปิดแท็บข้อสอบ = undefined ใช้ตัวเลขบนปก)
const TABS: {
  key: TabKey; label: string; icon: IconName; tab: string; ic: string;
  status: (d: DocCover, quiz: DocQuiz | undefined) => string;
}[] = [
  {
    key: "summary", label: "สรุป", icon: "sum",
    tab: "aria-[current=page]:bg-sun aria-[current=page]:border-sun-dk aria-[current=page]:shadow-sun-dk", ic: "bg-sun border-sun-dk",
    status: (d) => ({ done: "สรุปแล้ว", running: "กำลังสรุป", error: "สรุปไม่สำเร็จ", none: "ยังไม่สรุป" })[d.summaryState] ?? "ยังไม่สรุป",
  },
  {
    key: "quiz", label: "ข้อสอบ", icon: "quiz",
    tab: "aria-[current=page]:bg-pink aria-[current=page]:border-pink-dk aria-[current=page]:shadow-pink-dk", ic: "bg-pink border-pink-dk",
    status: (d, quiz) => {
      // ปกไม่รู้ว่ากำลังออกข้อสอบ (หลังบ้านเก็บสถานะงานไว้ที่ข้อสอบ) → ดูจากข้อสอบที่โหลดไว้ · ไม่งั้นออกครั้งแรกจะขึ้น "ยังไม่มี"
      if (quiz?.job?.status === "running") return "กำลังออก";
      const n = quiz ? quiz.questions.length : d.quizStats.questionCount;
      return n > 0 ? `${n} ข้อ` : "ยังไม่มี";
    },
  },
  {
    key: "qa", label: "ถาม-ตอบ", icon: "qa",
    tab: "aria-[current=page]:bg-sky aria-[current=page]:border-sky-dk aria-[current=page]:shadow-sky-dk", ic: "bg-sky border-sky-dk",
    status: (d) => (d.qaCount > 0 ? `${d.qaCount} คำถาม` : "ยังไม่มี"),
  },
  {
    key: "note", label: "โน้ต", icon: "note",
    tab: "aria-[current=page]:bg-mint aria-[current=page]:border-mint-dk aria-[current=page]:shadow-mint-dk", ic: "bg-mint border-mint-dk",
    status: (d) => (d.hasNote ? "มีโน้ต" : "ว่าง"),
  },
];

// แถว 4 แท็บ (จอเล็ก 2×2) · แท็บเป็นก้อนนูนกดแล้วยุบเหมือนปุ่ม
const TOOLS = "grid grid-cols-4 gap-3.5 mt-4.5 mb-1.5 max-md:gap-2.5 max-sm:grid-cols-2";
const TOOL =
  "group flex items-center gap-2.5 min-h-14.5 px-3.5 py-1.5 mb-1.25 bg-white border-2 border-line rounded-2xl shadow-edge-5 shadow-line " +
  "font-head font-medium text-md transition-[translate,box-shadow] duration-[80ms] active:translate-y-1 active:shadow-edge-1 " +
  "max-md:gap-2 max-md:px-2.5 max-md:py-2";

/**
 * ข้อสอบที่แท็บข้อสอบโหลดไว้แล้ว ไว้ทำบรรทัดสถานะ "กำลังออก" / "8 ข้อ" · ไม่โหลดเองถ้ายังไม่เคยเปิดแท็บข้อสอบ
 * กำลังออกข้อสอบแล้วย้ายไปแท็บอื่น (แท็บข้อสอบเลิกถาม) = ตัวนี้ถามต่อทุก 2.5 วิ จนเสร็จ ป้ายจึงเปลี่ยนเป็นจำนวนข้อเอง
 * อยู่แท็บข้อสอบ = ไม่ถาม (แท็บข้อสอบถามอยู่แล้ว จะได้ไม่ยิงซ้ำ 2 ชุด)
 */
function useQuizPeek(docId: string, tab: TabKey): DocQuiz | undefined {
  const running = (q: { state: { data?: DocQuiz } }) => tab !== "quiz" && q.state.data?.job?.status === "running";
  const peek = useQuery({
    queryKey: quizKeys.one(docId),
    queryFn: () => getQuiz(docId),
    enabled: running,
    refetchInterval: (q) => (running(q) ? POLL_MS : false),
    refetchIntervalInBackground: true,
  });
  return peek.data;
}

function BackLink() {
  return (
    <Link className="inline-flex items-center gap-1 justify-self-start py-1 pr-2 font-medium hover:underline hover:underline-offset-4" href="/docs">
      <Icon name="back" size={20} />เอกสารของฉัน
    </Link>
  );
}

export function DocShell({ children }: { children: ReactNode }) {
  const { docId } = useParams<{ docId: string }>();
  const pathname = usePathname() || "";
  const tab = (pathname.split("/")[3] ?? "summary") as TabKey;
  const doc = useDocument(docId);
  const quiz = useQuizPeek(docId, tab);

  const tabLabel = TABS.find((t) => t.key === tab)?.label ?? "";
  useEffect(() => {
    if (doc.data) document.title = `${tabLabel} ${doc.data.fileName} | EduGen`;
  }, [doc.data, tabLabel]);

  if (doc.isPending) {
    return (
      <main className="pt-5.5 pb-30" aria-busy="true" aria-label="กำลังโหลดเอกสาร">
        <div className="wrap max-w-page">
          <section className="pt-4">
            <BackLink />
            <Skeleton height={44} width="60%" className="mt-1.5" />
            <Skeleton height={28} width="40%" className="mt-2.5" />
            <div className={TOOLS}>{TABS.map((t) => <Skeleton key={t.key} height={58} />)}</div>
          </section>
        </div>
      </main>
    );
  }

  if (doc.isError) {
    const missing = errorCode(doc.error) === "not_found";
    return (
      <main className="pt-5.5 pb-30">
        <div className="wrap max-w-page grid gap-8.5">
          <BackLink />
          {missing ? (
            <EmptyState tint="plain" icon="find" title="ไม่พบเอกสารนี้" headingLevel={1}
              action={<ButtonLink tone="blue" href="/docs">ไปเอกสารของฉัน</ButtonLink>}>
              <p>เอกสารอาจถูกลบไปแล้ว หรือลิงก์นี้ไม่ใช่เอกสารของบัญชีที่เข้าสู่ระบบอยู่</p>
            </EmptyState>
          ) : (
            <ErrorState tag="โหลดเอกสารไม่สำเร็จ" title="เปิดเอกสารนี้ไม่ได้ตอนนี้" headingLevel={1}
              actions={<Button tone="blue" onClick={() => void doc.refetch()}><Icon name="retry" />ลองใหม่</Button>}>
              <p>{errorText(doc.error)}</p>
            </ErrorState>
          )}
        </div>
      </main>
    );
  }

  const d = doc.data;
  const failedPages = d.visionFailedPages ?? [];
  return (
    <main className="pt-5.5 pb-30">
      <div className="wrap max-w-page">
        <section className="pt-4">
          <BackLink />
          <h1 className="mt-0.5 text-[1.75rem] [overflow-wrap:anywhere]">{d.fileName}</h1>
          <div className="flex flex-wrap gap-2 mt-1.5 items-center">
            <Chip>{d.sourceType === "pdf" ? `PDF ${d.pageCount} หน้า` : "ข้อความที่พิมพ์"}</Chip>
            <Chip>แบ่งได้ {d.topicCount} เรื่อง</Chip>
            {d.createdAt && <span className="text-ink2 text-sm">อัปโหลด {thaiDate(d.createdAt)}</span>}
          </div>
          {failedPages.length > 0 && (
            <WarnLine>หน้า {failedPages.join(", ")} มีรูปที่อ่านไม่สำเร็จ ข้อความส่วนอื่นอ่านครบ</WarnLine>
          )}
          <nav className={TOOLS} aria-label="เครื่องมือของเอกสารนี้">
            {TABS.map((t) => (
              <Link key={t.key} className={`${TOOL} ${t.tab}`} href={`/docs/${docId}/${t.key}`} aria-current={t.key === tab ? "page" : undefined}>
                <span className={`size-10 rounded-md grid place-items-center border-2 flex-none group-aria-[current=page]:bg-white max-md:size-8.5 ${t.ic}`}>
                  <Icon name={t.icon} />
                </span>
                <span>
                  {t.label}
                  <small className="block font-body font-medium text-xs leading-[1.2] text-ink2 group-aria-[current=page]:text-ink max-md:hidden">
                    {t.status(d, quiz)}
                  </small>
                </span>
              </Link>
            ))}
          </nav>
        </section>
        <div className="mt-7">{children}</div>
      </div>
    </main>
  );
}
