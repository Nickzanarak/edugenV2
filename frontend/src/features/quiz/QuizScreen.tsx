"use client";
// แท็บข้อสอบ (02 §5.7) · หัวเอกสาร + แท็บมาจาก DocShell หน้านี้ทำแค่เนื้อในแท็บ
// สภาพ: กำลังโหลด · โหลดไม่สำเร็จ · ยังไม่มีข้อสอบ (ฟอร์มตั้งค่า) · กำลังออกข้อสอบ (ถามซ้ำเอง) · ออกข้อสอบไม่สำเร็จ
//       · ทำข้อสอบทีละข้อ · ผลสอบ + ผลวิเคราะห์ + เฉลย · ดูข้อที่ทำแล้ว · ดูผลวิเคราะห์ครั้งล่าสุด
//       · เพิ่มข้อสอบ (ฟอร์มเดิม + ยกเลิก) · หน้าทบทวน 1 ช่วง (กดจากปุ่มในผลวิเคราะห์ · 05-plan07 ข้อ 5.5)
// ?view=analysis (ลิงก์จากหน้าความก้าวหน้า) = เปิดผลวิเคราะห์ให้เลย แม้ยังมีข้อค้าง
// เลือกสภาพจากข้อมูลจริง (งาน · ข้อที่ยังไม่ส่ง · ผลส่ง) + ปุ่มที่ผู้ใช้กด (เพิ่มข้อสอบ / ดูข้อที่ทำแล้ว)
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { errorCode } from "@/shared/api/client";
import { errorText } from "@/shared/api/errors";
import { Button, ButtonLink } from "@/shared/ui/Button";
import { Icon } from "@/shared/ui/Icon";
import { FieldError, WarnLine } from "@/shared/ui/Notice";
import { Skeleton } from "@/shared/ui/Skeleton";
import { ErrorState, RunningState, type StepItem } from "@/shared/ui/StatusBox";
import { useToast } from "@/shared/ui/Toast";
import { patchCover, useDocument, type QuizStats } from "@/features/documents/api";
import { SaveToSetDialog, type SaveTarget } from "@/features/bank/SaveToSetDialog";
import { REVIEW_START_ERROR, reviewKeys, useReview, useStartReview } from "@/features/review/api";
import { ReviewAction } from "@/features/review/ReviewAction";
import { ReviewScreen } from "@/features/review/ReviewScreen";
import {
  DIFF_TH, JOB_REASON, MODE_TH, quizKeys, retakeQuiz, roomLeft, settingsOf, submitQuiz, TYPE_TH,
  useAnswer, useQuiz, useStartQuiz,
  type AnalysisRange, type DocQuiz, type QuizJob, type QuizQuestion, type SubmitResult,
} from "./api";
import { QuizPlay } from "./QuizPlay";
import { QuizAnalysis, QuizDone, QuizResult } from "./QuizReview";
import { QuizSetup } from "./QuizSetup";

// error ของคำขอ (โหลด · กดสร้าง · ทำใหม่)
const REQUEST_ERROR: Record<string, string> = {
  network: "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้ ตรวจสอบอินเทอร์เน็ตแล้วกดใหม่",
  server: "เซิร์ฟเวอร์ขัดข้อง กดใหม่อีกครั้ง",
  quota_full: "สร้างได้ไม่ถึงจำนวนที่ขอแล้ว ตัวเลข \"สร้างได้อีก\" อัปเดตให้แล้ว ลองลดจำนวนข้อ",
  bad_request: "การตั้งค่าไม่ถูกต้อง ลองเลือกใหม่",
};

const SUBMIT_ERROR: Record<string, string> = {
  ...REQUEST_ERROR,
  incomplete: "ยังมีข้อที่คำตอบยังไม่ถูกบันทึก ลองเลือกคำตอบข้อนั้นใหม่แล้วส่งอีกครั้ง",
  nothing_to_submit: "ข้อเหล่านี้ส่งไปแล้ว",
  submit_limit: "ส่งครบ 100 ครั้งแล้ว ส่งเพิ่มไม่ได้",
};

const STEP_LABEL: Record<string, string> = {
  topics: "อ่านหัวข้อในเอกสาร",
  questions: "ออกข้อสอบ",
  topup: "เก็บตกให้ครบ",
  convert: "ทำเป็นโจทย์ประยุกต์",
};

type View = "auto" | "setup" | "done" | "analysis";

export function QuizScreen() {
  const { docId } = useParams<{ docId: string }>();
  const qc = useQueryClient();
  const { showToast } = useToast();
  const cover = useDocument(docId);
  const [view, setView] = useState<View>("auto");
  const [just, setJust] = useState<SubmitResult | null>(null);
  const [saved, setSaved] = useState<Set<string>>(() => new Set());
  const [saveTarget, setSaveTarget] = useState<SaveTarget | null>(null);
  const [seenError, setSeenError] = useSeenError(docId);
  /** เปิดหน้าทบทวนของช่วงนี้แทนเนื้อในแท็บ · null = ไม่เปิด (กลับไปที่เดิม) */
  const [reviewChunk, setReviewChunk] = useState<number | null>(null);

  // ลิงก์ ?view=analysis · อ่านจาก location ตรง ๆ (useSearchParams ทำให้ next build บังคับครอบ Suspense)
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("view") === "analysis") setView("analysis");
  }, []);

  const quiz = useQuiz(docId, (status, data) => {
    if (status !== "done") return;
    const j = data.job;
    const added = j?.added ?? 0;
    showToast(j?.requested && added < j.requested ? `ขอ ${j.requested} ข้อ ได้มา ${added} ข้อ` : `ได้ข้อสอบใหม่ ${added} ข้อ`);
  });
  const start = useStartQuiz(docId, () => { setView("auto"); setJust(null); });

  // ข้อทบทวน: สภาพปุ่มต้องรู้ทั้งผลวิเคราะห์ (quiz) และงาน/รายการทบทวน (review) · ถามซ้ำเฉพาะตอนงานทบทวนกำลังทำ
  const review = useReview(docId, (status, d) => {
    const j = d.job;
    // ผู้ใช้กดกลับออกมาระหว่างรอ = บอกว่าเสร็จแล้ว (ถ้ายังเปิดหน้าทบทวนช่วงนั้นอยู่ ข้อขึ้นให้เห็นเอง)
    if (status === "done" && j?.chunk != null && j.chunk !== reviewChunk && (j.added ?? 0) > 0) {
      showToast(`ได้ข้อทบทวน ${j.added} ข้อ กด "ทบทวนต่อ" ในผลวิเคราะห์`);
    }
  });
  const startReview = useStartReview(docId);
  const openReview = (chunk: number) => { setReviewChunk(chunk); window.scrollTo({ top: 0 }); };
  const onStartReview = (chunk: number) => startReview.mutate(chunk, {
    onSuccess: () => openReview(chunk),
    onError: (err) => {
      if (errorCode(err) === "review_not_allowed") {
        void qc.invalidateQueries({ queryKey: reviewKeys.one(docId) });
        void qc.invalidateQueries({ queryKey: quizKeys.one(docId) });
      }
    },
  });
  const answer = useAnswer(docId);

  const submit = useMutation({
    mutationFn: async () => {
      await answer.flush();
      return submitQuiz(docId);
    },
    onSuccess: async (r) => {
      setJust(r);
      void qc.invalidateQueries({ queryKey: ["progress"] });
      await qc.invalidateQueries({ queryKey: quizKeys.one(docId) });
      window.scrollTo({ top: 0 });
    },
    onError: (err) => {
      const code = errorCode(err);
      if (code === "incomplete" || code === "nothing_to_submit") void qc.invalidateQueries({ queryKey: quizKeys.one(docId) });
    },
  });

  const retake = useMutation({
    mutationFn: () => retakeQuiz(docId),
    onSuccess: (d) => {
      qc.setQueryData(quizKeys.one(docId), d);
      setJust(null);
      setView("auto");
      window.scrollTo({ top: 0 });
    },
  });

  // ป้ายใต้แท็บ "8 ข้อ" และคะแนนล่าสุดในรายการ ต้องตรงกับข้อสอบจริง → แก้ปกที่จำไว้ (ไม่ยิง API เพิ่ม)
  const stats = quiz.data ? statsOf(quiz.data) : null;
  const have = cover.data?.quizStats;
  useEffect(() => {
    if (!stats || !have) return;
    if (stats.questionCount === have.questionCount && stats.submitCount === have.submitCount
      && stats.lastScore === have.lastScore && stats.lastTotal === have.lastTotal) return;
    // รวมของเดิม: lastFull / prevFull คิดที่หลังบ้าน ไม่มีในข้อมูลข้อสอบ
    const quizStats = { ...have, ...stats };
    patchCover(qc, docId, stats.questionCount > 0 ? { quizStats, status: "active" } : { quizStats });
    // ดูแค่ตัวเลข (stats เป็นของใหม่ทุกครั้งที่วาด)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stats?.questionCount, stats?.submitCount, stats?.lastScore, stats?.lastTotal, have, qc, docId]);

  if (quiz.isPending) {
    return (
      <div className="grid gap-4" aria-busy="true" aria-label="กำลังโหลดข้อสอบ">
        <Skeleton height={34} width="30%" />
        <Skeleton height={14} />
        <Skeleton height={60} className="mt-4" />
        <Skeleton height={66} />
        <Skeleton height={66} />
      </div>
    );
  }

  if (quiz.isError && !quiz.data) {
    return (
      <ErrorState tag="โหลดข้อสอบไม่สำเร็จ" title="เปิดข้อสอบของเอกสารนี้ไม่ได้ตอนนี้"
        actions={<Button tone="pink" onClick={() => void quiz.refetch()}><Icon name="retry" />ลองใหม่</Button>}>
        <p>ข้อสอบและคะแนนของคุณยังอยู่ครบ แค่ดึงมาไม่สำเร็จ {errorText(quiz.error, REQUEST_ERROR)}</p>
      </ErrorState>
    );
  }

  const data = quiz.data;
  const job = data.job;
  const all = data.questions;
  const open = all.filter((q) => q.lockedAt === null);
  const locked = all.filter((q) => q.lockedAt !== null);
  const canAdd = roomLeft(all, "mcq") > 0 || roomLeft(all, "tf") > 0;

  const startError = start.isError ? <FieldError>{errorText(start.error, REQUEST_ERROR)}</FieldError> : null;
  const onStart = (s: Parameters<typeof start.mutate>[0]) => {
    start.mutate(s, {
      onError: (err) => {
        if (errorCode(err) === "quota_full") void qc.invalidateQueries({ queryKey: quizKeys.one(docId) });
      },
    });
  };
  const openSetup = () => { start.reset(); setView("setup"); };
  const onSave = (q: QuizQuestion) => setSaveTarget({ docId, qid: q.qid, question: q.question });

  const dialog = (
    <SaveToSetDialog
      target={saveTarget}
      onClose={() => setSaveTarget(null)}
      onSaved={(qid, title) => {
        setSaveTarget(null);
        setSaved((s) => new Set(s).add(qid));
        showToast(title ? `เก็บลงชุด "${title}" แล้ว` : "เก็บลงคลังแล้ว");
      }}
    />
  );

  /** กล่อง "ออกข้อสอบไม่สำเร็จ" · มีข้อสอบอยู่แล้ว = กดกลับไปทำต่อได้ (จำไว้ ไม่โชว์ซ้ำ) */
  function jobError(job: QuizJob) {
    const code = job.errorCode ?? "";
    const corrupt = code === "document_corrupt";
    const s = settingsOf(job);
    return (
      <ErrorState tag="ออกข้อสอบไม่สำเร็จ" title={JOB_REASON[code] ?? "เกิดข้อผิดพลาด"}
        actions={
          <>
            <Button tone="pink" disabled={start.isPending} onClick={() => onStart({ ...s, count: Math.max(1, Math.min(s.count, roomLeft(all, s.type))) })}>
              <Icon name="retry" />{start.isPending ? "กำลังเริ่มใหม่…" : "ลองใหม่"}
            </Button>
            <Button onClick={openSetup}>เปลี่ยนการตั้งค่า</Button>
            {corrupt && <ButtonLink href="/">อัปโหลดใหม่</ButtonLink>}
            {all.length > 0 && (
              <Button onClick={() => setSeenError(job.startedAt)}>{open.length > 0 ? "กลับไปทำข้อสอบ" : "ดูผลสอบ"}</Button>
            )}
          </>
        }>
        <p>
          {corrupt
            ? "ลองใหม่คงไม่หาย ลองลบเอกสารนี้แล้วอัปโหลดไฟล์เดิมอีกครั้ง"
            : `ยังไม่นับจำนวนข้อ ${TYPE_TH[s.type]}สร้างได้อีก ${roomLeft(all, s.type)} ข้อเท่าเดิม กดลองใหม่ได้เลย`}
        </p>
        {code === "no_new_questions" && <p>ข้อสอบเดิมอาจครอบคลุมเนื้อหาแล้ว ลองเปลี่ยนชนิด รูปแบบ หรือระดับความยาก</p>}
        {startError}
      </ErrorState>
    );
  }

  const rd = review.data;
  const renderReview = rd
    ? (r: AnalysisRange): ReactNode => {
      const mine = startReview.variables === r.chunk;
      return (
        <ReviewAction r={r} review={rd} onStart={onStartReview} onOpen={openReview}
          starting={startReview.isPending && mine}
          startError={startReview.isError && mine
            ? <FieldError>{errorText(startReview.error, REVIEW_START_ERROR)}</FieldError> : null} />
      );
    }
    : undefined;

  let body;
  if (reviewChunk !== null) {
    body = <ReviewScreen docId={docId} chunk={reviewChunk} onBack={() => { setReviewChunk(null); window.scrollTo({ top: 0 }); }} />;
  } else if (job?.status === "running") {
    body = (
      <RunningState label="กำลังออกข้อสอบ" startedAt={job.startedAt} title={runTitle(job)} steps={runSteps(job)} color="pink">
        {quiz.isError && <WarnLine>เช็กสถานะไม่สำเร็จชั่วคราว ระบบจะลองใหม่เอง</WarnLine>}
        {job.mode === "applied" && <p className="font-medium">โจทย์ประยุกต์ใช้เวลานานกว่าปกติราว 2–3 เท่า</p>}
        <p className="text-ink2">กรุณารอสักครู่</p>
      </RunningState>
    );
  } else if (job?.status === "error" && seenError !== job.startedAt && view !== "setup") {
    body = jobError(job);
  } else if (view === "setup" || all.length === 0) {
    body = (
      <QuizSetup
        key={job?.startedAt ?? "first"}
        questions={all}
        initial={settingsOf(job)}
        empty={all.length === 0}
        pending={start.isPending}
        error={startError}
        onStart={onStart}
        onCancel={view === "setup" ? () => setView("auto") : undefined}
      />
    );
  } else if (view === "analysis" && data.analysis && open.length > 0) {
    body = (
      <QuizAnalysis analysis={data.analysis} renderAction={renderReview}
        onBack={() => { setView("auto"); window.scrollTo({ top: 0 }); }} />
    );
  } else if (view === "done" && locked.length > 0 && open.length > 0) {
    body = <QuizDone questions={locked} submits={data.submits} saved={saved} onSave={onSave} onBack={() => setView("auto")} />;
  } else if (open.length > 0) {
    body = (
      <QuizPlay
        key={open.map((q) => q.qid).join(",")}
        questions={open}
        all={all}
        submits={data.submits}
        sub={subLine(data, open)}
        saved={saved}
        answerError={answer.error}
        onChoose={answer.choose}
        onSave={onSave}
        submitting={submit.isPending}
        submitError={submit.isError ? <FieldError>{errorText(submit.error, SUBMIT_ERROR)}</FieldError> : null}
        onSubmit={() => submit.mutate()}
        canAdd={canAdd}
        onAdd={openSetup}
        onShowDone={() => { setView("done"); window.scrollTo({ top: 0 }); }}
        onShowAnalysis={data.analysis ? () => { setView("analysis"); window.scrollTo({ top: 0 }); } : undefined}
      />
    );
  } else {
    const last = data.submits[data.submits.length - 1];
    body = (
      <QuizResult
        questions={all}
        submits={data.submits}
        analysis={data.analysis}
        renderAction={renderReview}
        saved={saved}
        onSave={onSave}
        animate={just !== null && just.no === last?.no}
        retaking={retake.isPending}
        retakeError={retake.isError ? <FieldError>{errorText(retake.error, REQUEST_ERROR)}</FieldError> : null}
        onRetake={() => retake.mutate()}
        canAdd={canAdd}
        onAdd={openSetup}
      />
    );
  }

  return <>{body}{dialog}</>;
}

// ---------------------------------------------------------------- ตัวช่วย

function statsOf(d: DocQuiz): QuizStats {
  const last = d.submits[d.submits.length - 1];
  return {
    questionCount: d.questions.length,
    submitCount: d.submits.length,
    lastScore: last ? last.score : null,
    lastTotal: last ? last.total : null,
  };
}

/** "ปรนัย 5 ข้อ ถามจากเนื้อหา ระดับปานกลาง" */
function runTitle(job: QuizJob): string {
  const s = settingsOf(job);
  return `${TYPE_TH[s.type]} ${s.count} ข้อ ${MODE_TH[s.mode]} ระดับ${DIFF_TH[s.difficulty]}`;
}

/**
 * ขั้นตาม job.step (02 §5.7): topics → questions → topup (เฉพาะตอนเก็บตก) → convert (เฉพาะโหมดประยุกต์)
 * ยังไม่มี step = เพิ่งเริ่ม ถือว่าอยู่ขั้นแรก · หัวข้อเคยดึงแล้ว หลังบ้านข้ามไป questions เลย = ขั้นแรกขึ้น "เสร็จ"
 */
function runSteps(job: QuizJob): StepItem[] {
  const keys = ["topics", "questions"];
  if (job.step === "topup") keys.push("topup");
  if (job.mode === "applied") keys.push("convert");
  const at = Math.max(0, keys.indexOf(job.step ?? "topics"));
  return keys.map((k, i) => ({ key: k, label: STEP_LABEL[k], state: i < at ? "done" : i === at ? "now" : "wait" }));
}

/** บรรทัดใต้ "ข้อ 1 จาก 4": ได้ไม่ครบที่ขอ (งานล่าสุดเสร็จหลังส่งครั้งล่าสุด) · หรือทำใหม่ทั้งชุด */
function subLine(d: DocQuiz, open: QuizQuestion[]): string | null {
  const j = d.job;
  const last = d.submits[d.submits.length - 1];
  const fresh = j?.status === "done" && j.finishedAt && (!last || Date.parse(j.finishedAt) > Date.parse(last.at));
  if (fresh && j?.requested && (j.added ?? 0) < j.requested) return `ชุดใหม่ ขอ ${j.requested} ข้อ ได้มา ${j.added ?? 0} ข้อ`;
  if (last && open.length === d.questions.length) return "รอบใหม่ คะแนนครั้งก่อนยังเก็บไว้";
  return null;
}

/**
 * งานออกข้อที่พังแล้วผู้ใช้กด "กลับไปทำข้อสอบ" = ไม่ต้องโชว์กล่องพังซ้ำทุกครั้งที่เปิดแท็บ
 * จำ startedAt ของงานที่ปิดไว้ในเครื่อง (ต่อเอกสาร) · งานใหม่พังอีก = โชว์ใหม่
 */
function useSeenError(docId: string): [string | null, (startedAt: string) => void] {
  const key = `edugen.quizErrorSeen.${docId}`;
  const [seen, setSeen] = useState<string | null>(() => {
    if (typeof window === "undefined") return null;
    try { return window.localStorage.getItem(key); } catch { return null; }
  });
  const mark = (startedAt: string) => {
    setSeen(startedAt);
    try { window.localStorage.setItem(key, startedAt); } catch { /* เก็บไม่ได้ก็แค่โชว์ซ้ำ */ }
  };
  return [seen, mark];
}
