"use client";
// งานเบื้องหลัง (สรุป · ออกข้อสอบ) ใช้ร่วมกันทุกเครื่องมือ (02 §2.2 · 03 รอบ ค/ง)
// - กดเริ่ม = POST ตอบทันทีพร้อม job.status = "running" → ถาม GET ทุก 2.5 วิ จนเป็น "done" / "error"
// - GET กับ POST ตอบหน้าตาเดียวกัน ({job, …ผล}) จึงเอาคำตอบของ POST ใส่ที่จำไว้ได้เลย แล้วการถามซ้ำเริ่มเอง
// - รีเฟรชหน้าระหว่างรอ = GET ได้ "running" ก็ถามต่อเอง (ไม่เริ่มงานใหม่) · กดซ้ำตอนกำลังทำ หลังบ้านไม่เริ่มใหม่
// - ค้างเกิน 10 นาที หลังบ้านตอบ error job_timeout เอง
// ใช้ react-query จำผล จึงไม่ต้องมีตัวเช็ก "หน้ายังเปิดอยู่ไหม" เอง (ปัญหาข้อ 3 ของรอบ 4ก)
import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

export type JobStatus = "running" | "done" | "error";

/** สถานะงานจากหลังบ้าน (JobOut) · ข้อสอบมีช่องเพิ่ม requested / added / type / mode / difficulty / choices */
export type Job = {
  status: JobStatus;
  /** ขั้นที่กำลังทำ · สรุป map / reduce · ข้อสอบ topics / questions / topup / convert · ไม่มีก็ได้ */
  step: string | null;
  startedAt: string;
  finishedAt: string | null;
  error: string | null;
  /** รหัสสั้นตอนพัง เช่น ai_failed, job_timeout → แปลงเป็นไทยด้วย errorText */
  errorCode: string | null;
};

/** ถามสถานะทุก 2.5 วิ (02 §2.2: ทุก 2–3 วินาที) */
export const POLL_MS = 2500;

/**
 * อ่านผลของเครื่องมือที่มีงานเบื้องหลัง · ระหว่าง job.status = "running" ถามซ้ำเอง
 * onFinish เรียกครั้งเดียวตอนงานเปลี่ยนจาก running เป็น done / error (เช่น ให้หัวเอกสารโหลดป้ายใหม่)
 */
export function useJobQuery<T extends { job: Job | null }>({ queryKey, queryFn, onFinish }: {
  queryKey: QueryKey;
  queryFn: () => Promise<T>;
  onFinish?: (status: JobStatus, data: T) => void;
}) {
  const q = useQuery({
    queryKey,
    queryFn,
    refetchInterval: (query) => (query.state.data?.job?.status === "running" ? POLL_MS : false),
    // เปิดแท็บอื่นของเบราว์เซอร์ทิ้งไว้ ก็ยังถามต่อ กลับมาจะเห็นผลทันที
    refetchIntervalInBackground: true,
  });

  const status = q.data?.job?.status;
  const prev = useRef(status);
  const finish = useRef(onFinish);
  useEffect(() => {
    finish.current = onFinish;
  });
  useEffect(() => {
    if (prev.current === "running" && (status === "done" || status === "error") && q.data) {
      finish.current?.(status, q.data);
    }
    prev.current = status;
  }, [status, q.data]);

  return q;
}

/** ปุ่มเริ่มงาน: POST แล้วเอาคำตอบใส่ที่จำไว้ทันที (หน้าจอเปลี่ยนเป็น "กำลังทำ" และเริ่มถามซ้ำ) */
export function useStartJob<T extends { job: Job | null }, V = void>({ queryKey, mutationFn, onStarted }: {
  queryKey: QueryKey;
  mutationFn: (vars: V) => Promise<T>;
  onStarted?: (data: T) => void;
}) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: (data) => {
      qc.setQueryData(queryKey, data);
      onStarted?.(data);
    },
  });
}
