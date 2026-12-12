// ตัวเรียก API กลาง: แนบบัตรผ่าน → ส่ง → ได้ JSON กลับ · พังแล้วโยน ApiError ที่มี code สั้น ๆ
// หลังบ้านทางใหม่ตอบ error เป็น {"detail": {"code", "message"}} · หน้าเว็บแปลง code เป็นข้อความไทยเอง (api/errors.ts)
// หน้าเว็บใหม่เรียกแค่ทางใหม่ (/documents… /bank/sets… /export/sets…) ไม่เรียกทางเดิม
import { authHeaders } from "../auth/session";

export function apiBase(): string {
  const env = process.env.NEXT_PUBLIC_API?.trim();
  return (env || "http://localhost:8000").replace(/\/+$/, "");
}

export class ApiError extends Error {
  constructor(
    /** HTTP status · 0 = เชื่อมต่อไม่ได้ (เน็ตหลุด / หลังบ้านปิด) */
    public status: number,
    /** รหัสสั้นจากหลังบ้าน เช่น not_found, quota_full · หรือที่หน้าเว็บตั้งเอง: network, unauthorized, http_500 */
    public code: string,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function errorCode(err: unknown): string {
  return err instanceof ApiError ? err.code : "unknown";
}

// ได้ 401 → AuthProvider เปิดป๊อปอัป "เข้าสู่ระบบก่อนนะ" (02 §6.1)
let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: (() => void) | null): void {
  onUnauthorized = fn;
}

type Options = {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  /** ส่งเป็น JSON */
  json?: unknown;
  /** ส่งเป็นฟอร์ม (อัปโหลดไฟล์) */
  form?: FormData;
  signal?: AbortSignal;
};

function readError(status: number, body: unknown): ApiError {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (detail && typeof detail === "object" && !Array.isArray(detail) && "code" in detail) {
    const d = detail as { code: string; message?: string };
    return new ApiError(status, d.code, d.message ?? d.code);
  }
  // 401 ของตัวตรวจล็อกอิน และ 422 ของ FastAPI ไม่มี code
  const fallback = status === 401 ? "unauthorized" : status === 422 ? "bad_request" : status === 404 ? "not_found" : `http_${status}`;
  return new ApiError(status, fallback, typeof detail === "string" ? detail : `HTTP ${status}`);
}

async function send(path: string, { method = "GET", json, form, signal }: Options): Promise<Response> {
  const headers: Record<string, string> = await authHeaders();
  let body: BodyInit | undefined;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form) {
    body = form; // ไม่ตั้ง Content-Type เอง ให้เบราว์เซอร์ใส่ boundary
  }

  let res: Response;
  try {
    res = await fetch(`${apiBase()}${path}`, { method, headers, body, signal });
  } catch (e) {
    if ((e as Error)?.name === "AbortError") throw e;
    throw new ApiError(0, "network", "เชื่อมต่อเซิร์ฟเวอร์ไม่ได้");
  }

  if (!res.ok) {
    const isJson = (res.headers.get("content-type") || "").includes("application/json");
    const parsed = isJson ? await res.json().catch(() => null) : null;
    const err = readError(res.status, parsed);
    if (res.status === 401) onUnauthorized?.();
    throw err;
  }
  return res;
}

/** เรียก API แล้วได้ JSON กลับ */
export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const res = await send(path, options);
  return (await res.json()) as T;
}

/** เรียก API ที่ตอบเป็นไฟล์ (ส่งออก PDF · รอบ 4ข) */
export async function apiFile(path: string, options: Options = {}): Promise<{ blob: Blob; fileName: string | null }> {
  const res = await send(path, options);
  return { blob: await res.blob(), fileName: fileNameFrom(res.headers.get("content-disposition")) };
}

/**
 * ชื่อไฟล์จากหัว Content-Disposition
 * อ่าน filename*=UTF-8''… (ชื่อไทยจริง) ก่อน filename="…" (ชื่อสำรอง ASCII ที่ตัวไทยกลายเป็น _)
 * = แก้บั๊ก 1 ของหน้าเว็บเดิม (useBank.ts:16 อ่าน filename= ก่อน ชื่อไทยเลยเพี้ยน)
 */
export function fileNameFrom(disposition: string | null): string | null {
  if (!disposition) return null;
  const star = /filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)/.exec(disposition);
  if (star) {
    try {
      return decodeURIComponent(star[1].trim().replace(/^"|"$/g, ""));
    } catch {
      /* ถอดไม่ได้ ใช้ชื่อสำรอง */
    }
  }
  const plain = /filename\s*=\s*"?([^";]+)"?/.exec(disposition);
  return plain ? plain[1].trim() : null;
}
