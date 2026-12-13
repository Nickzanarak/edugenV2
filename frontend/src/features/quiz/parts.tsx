// ชิ้นเล็กที่หน้าทำข้อสอบและหน้าผลสอบใช้ร่วมกัน
import { Button } from "@/shared/ui/Button";
import { Chip } from "@/shared/ui/Chip";
import { Icon } from "@/shared/ui/Icon";
import { DIFF_TH, TYPE_TH, type QuizQuestion } from "./api";

/** ป้ายชนิด / ระดับ (+ "ประยุกต์" เฉพาะข้อประยุกต์) */
export function QuestionChips({ q }: { q: QuizQuestion }) {
  return (
    <>
      <Chip color="pink">{TYPE_TH[q.type]}</Chip>
      {q.mode === "applied" && <Chip>ประยุกต์</Chip>}
      <Chip>{DIFF_TH[q.difficulty] ?? q.difficulty}</Chip>
    </>
  );
}

/** ปุ่ม "เก็บลงคลัง" · เก็บแล้วยังกดได้ (เก็บลงชุดอื่นเพิ่ม ป๊อปอัปบอกเองว่าชุดไหนมีแล้ว) */
export function SaveButton({ saved, onClick }: { saved: boolean; onClick: () => void }) {
  return (
    <Button size="sm" tone={saved ? "mint" : "plain"} onClick={onClick}>
      <Icon name={saved ? "check" : "save"} size={20} />
      {saved ? "เก็บแล้ว" : "เก็บลงคลัง"}
    </Button>
  );
}
