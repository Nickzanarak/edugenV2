// แถบเทาตอนกำลังโหลด · ผู้อ่านหน้าจอได้ยิน "กำลังโหลด" จาก label ของกล่องที่ครอบ
import type { CSSProperties } from "react";

export function Skeleton({ height = 24, width, className, style }: {
  height?: number; width?: number | string; className?: string; style?: CSSProperties;
}) {
  return (
    <div
      className={
        "rounded-lg bg-size-[300%_100%] animate-shimmer " +
        "bg-[linear-gradient(90deg,var(--color-wash)_30%,var(--color-shine)_50%,var(--color-wash)_70%)]" +
        (className ? ` ${className}` : "")
      }
      aria-hidden="true"
      style={{ height, width, ...style }}
    />
  );
}
