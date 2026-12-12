"use client";
// ตัวครอบทั้งเว็บ: ที่จำข้อมูลจาก API (react-query) · ล็อกอิน · ข้อความลอย
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { ApiError } from "./api/client";
import { AuthProvider } from "./auth/AuthProvider";
import { ToastProvider } from "./ui/Toast";

function makeClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        // error 4xx (ไม่พบ · ไม่มีสิทธิ์ · ข้อมูลผิด) ลองซ้ำก็ไม่หาย · 5xx / เน็ตหลุด ลองซ้ำอีก 1 ครั้ง
        retry: (count, err) => !(err instanceof ApiError && err.status >= 400 && err.status < 500) && count < 1,
      },
      mutations: { retry: false },
    },
  });
}

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(makeClient);
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>
        <AuthProvider>{children}</AuthProvider>
      </ToastProvider>
    </QueryClientProvider>
  );
}
