import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    // หน้าเว็บเดิม (ก่อนแชท 4) ไม่ตรวจ: มี error เดิม 4 จุดจากกฎใหม่ของ React (setState ใน effect)
    // ไม่แก้เพราะจะลบทั้งชุดในรอบ 4ค · ลบบรรทัดพวกนี้พร้อมกัน
    "src/app/(old)/**",
    "src/components/**",
    "src/hooks/**",
    "src/services/**",
    "src/lib/**",
    "src/schemas/**",
    "src/types/**",
    "src/utils/**",
    "src/constants/**",
  ]),
]);

export default eslintConfig;
