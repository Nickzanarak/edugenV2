// คำตอบถาม-ตอบเป็น markdown (02 §5.8 · 03 รอบ จ ปัญหาข้อ 3): AI ใช้ **ตัวหนา** และรายการ "- "
// แสดงแบบปลอดภัย:
// - ไม่ใช้ rehype-raw → HTML ในคำตอบกลายเป็นตัวหนังสือธรรมดา ไม่ถูกรัน (react-markdown ค่าเริ่มต้น)
// - เปิดเฉพาะชิ้นที่ต้องใช้ ที่เหลือ (ลิงก์ รูป) แกะเหลือแค่ข้อความ → ไม่มีลิงก์พาออกนอกเว็บ ไม่โหลดรูปจากที่อื่น
// - หัวข้อ markdown (#) แสดงเป็นบรรทัดตัวหนา ไม่ใช่ h1–h6 (หัวข้อของหน้าจะได้ไม่ปนกับคำตอบ)
// - ขึ้นบรรทัดเดียว (ไม่เว้นบรรทัด) ก็ขึ้นบรรทัดใหม่ตามที่ AI เขียน (whitespace-pre-line) ไม่ต่อเป็นบรรทัดเดียว
import Markdown, { type Components } from "react-markdown";

const ALLOWED = [
  "p", "strong", "em", "del", "ul", "ol", "li", "br", "hr", "blockquote", "code", "pre",
  "h1", "h2", "h3", "h4", "h5", "h6",
];

const HEAD = "font-head font-medium text-lg";

const PARTS: Components = {
  p: ({ children }) => <p className="whitespace-pre-line">{children}</p>,
  strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
  ul: ({ children }) => <ul className="list-disc pl-[1.3em] grid gap-1">{children}</ul>,
  ol: ({ children }) => <ol className="list-decimal pl-[1.5em] grid gap-1">{children}</ol>,
  li: ({ children }) => <li className="pl-1 whitespace-pre-line [&>ul]:mt-1 [&>ol]:mt-1">{children}</li>,
  hr: () => <hr className="border-t-2 border-soft" />,
  blockquote: ({ children }) => <blockquote className="pl-3.5 border-l-4 border-sky-dk">{children}</blockquote>,
  code: ({ children }) => <code className="px-1.5 rounded-xs bg-wash text-[.95em]">{children}</code>,
  // โค้ดหลายบรรทัด: กล่องเทากล่องเดียว (ตัว code ข้างในไม่ต้องมีพื้นซ้อนอีกชั้น)
  pre: ({ children }) => (
    <pre className="px-3.5 py-2.5 rounded-md bg-wash whitespace-pre-wrap [overflow-wrap:anywhere] [&>code]:px-0 [&>code]:bg-transparent">
      {children}
    </pre>
  ),
  h1: ({ children }) => <p className={HEAD}>{children}</p>,
  h2: ({ children }) => <p className={HEAD}>{children}</p>,
  h3: ({ children }) => <p className={HEAD}>{children}</p>,
  h4: ({ children }) => <p className={HEAD}>{children}</p>,
  h5: ({ children }) => <p className={HEAD}>{children}</p>,
  h6: ({ children }) => <p className={HEAD}>{children}</p>,
};

export function AnswerText({ text }: { text: string }) {
  return (
    <div className="grid gap-2.5 [overflow-wrap:anywhere]">
      <Markdown allowedElements={ALLOWED} unwrapDisallowed components={PARTS}>{text}</Markdown>
    </div>
  );
}
