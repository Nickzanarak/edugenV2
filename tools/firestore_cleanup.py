"""ล้างข้อมูลใน Firestore (รอบ ฉ) · ค่าเริ่มต้น = นับอย่างเดียว ไม่ลบอะไร

2 คำสั่ง:
  old-data    ล้างข้อมูลระบบเดิม (เจ้าของตัดสิน 2026-12-11 ไม่ย้ายข้อมูล ลบได้ทั้งหมด):
              ทุกบัญชี: histories · notes · bank
              summaries (บันทึกการสรุป) ทุกบัญชี ยกเว้น test-redesign-b (เป็นของระบบใหม่)
              แฟ้มข้อมูลบัญชี users/{uid} ของบัญชี Google (uid ไม่ขึ้นต้น test-) · ไม่แตะบัญชีล็อกอิน (Firebase Auth)
              test-redesign-b: เอกสารที่ไม่อยู่ในรายการเก็บ (เอกสารทดสอบที่แบ่งด้วย AI ปลอม)
  test-users  ล้างบัญชีทดสอบ users/test-* ทั้งหมด (01 §9 ข้อ 23)
              กันเอกสาร 4 ชิ้นที่เก็บไว้ใน test-redesign-b เสมอ เว้นแต่ใส่ --include-kept

ไม่แตะเลย: เอกสารที่เก็บไว้ (KEEP_DOCS) · documents / bankSets ของบัญชีจริง (แค่รายงาน) · กล่องอื่นที่ไม่รู้จัก (แค่รายงาน)

ใช้ (จากโฟลเดอร์โปรเจกต์):
  .venv/Scripts/python.exe tools/firestore_cleanup.py old-data                       นับอย่างเดียว
  .venv/Scripts/python.exe tools/firestore_cleanup.py old-data --delete --confirm ลบ  ลบจริง แล้วนับซ้ำ
  .venv/Scripts/python.exe tools/firestore_cleanup.py test-users [--uid test-x]       นับอย่างเดียว
ต้องตั้ง PYTHONIOENCODING=utf-8 บน Windows (ข้อความไทย)
"""
import argparse
import os
import sys
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Set

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# เอกสารที่เก็บไว้ (แบ่งด้วย AI จริง มีสรุป/ข้อสอบ/ถาม-ตอบแล้ว · ใช้เทสต์ต่อในแชท 4)
KEEP_DOCS: Dict[str, Set[str]] = {
    "test-redesign-b": {
        "UDtX4aiko75EcN4Ea6cE",   # bio
        "kKkqYP5XuCZ1hfzFZEg2",   # automata
        "iyraTcLUpcQK63M7U4JL",   # math_m1
        "qGlsZTCjYW8sJqR0VW6K",   # astronomy (ทางสำรอง 1 ก้อน)
    }
}
OLD_COLLECTIONS = ("histories", "notes", "bank")
KEEP_SUMMARY_UIDS = {"test-redesign-b"}
# กล่องที่ไม่มีกล่องย่อย นับแบบเร็ว (ไม่ต้องไล่ลงไปทีละแฟ้ม)
LEAF = {"histories", "notes", "bank", "summaries", "parts", "chunks", "slots", "qa", "questions"}
TEST_PREFIX = "test-"
CONFIRM_WORD = "ลบ"


@dataclass
class Item:
    label: str                 # เช่น "users/abc…/histories"
    count: int                 # จำนวนแฟ้มที่จะหาย
    delete: Callable[[], None]


def short_uid(uid: str) -> str:
    """บัญชีจริงโชว์แค่ต้น uid (ไม่พิมพ์ทั้งหมด) · บัญชีทดสอบโชว์เต็ม"""
    return uid if uid.startswith(TEST_PREFIX) else uid[:6] + "…"


# ---------------------------------------------------------------- นับ

def count_collection(coll) -> int:
    """จำนวนแฟ้มทั้งหมดในกล่องนี้ รวมทุกชั้นข้างใต้"""
    if coll.id in LEAF:
        return sum(1 for _ in coll.select([]).stream())
    existing = {s.id for s in coll.select([]).stream()}
    total = len(existing)
    for ref in coll.list_documents():
        total += sum(count_collection(c) for c in ref.collections())
    return total


def count_doc_tree(ref) -> int:
    """แฟ้มนี้ (ถ้ามีตัว) + ทุกอย่างข้างใต้"""
    own = 1 if ref.get().exists else 0
    return own + sum(count_collection(c) for c in ref.collections())


# ---------------------------------------------------------------- วางแผน

def _rdel(db, ref):
    return lambda: db.recursive_delete(ref)


def plan_old_data(db):
    """คืน (รายการที่จะลบ, รายการที่ไม่แตะ) · ไม่เขียนอะไร"""
    items: List[Item] = []
    kept: List[str] = []
    for user_ref in db.collection("users").list_documents():
        uid = user_ref.id
        name = f"users/{short_uid(uid)}"
        cols = {c.id: c for c in user_ref.collections()}
        for col in OLD_COLLECTIONS:
            if col in cols:
                items.append(Item(f"{name}/{col}", count_collection(cols[col]), _rdel(db, cols[col])))
        if "summaries" in cols:
            n = count_collection(cols["summaries"])
            if uid in KEEP_SUMMARY_UIDS:
                kept.append(f"{name}/summaries {n} แฟ้ม (บันทึกของระบบใหม่)")
            else:
                items.append(Item(f"{name}/summaries", n, _rdel(db, cols["summaries"])))
        if not uid.startswith(TEST_PREFIX) and user_ref.get().exists:
            items.append(Item(f"{name} (แฟ้มข้อมูลบัญชี)", 1, user_ref.delete))
        if "documents" in cols:
            keep = KEEP_DOCS.get(uid, set())
            for d in cols["documents"].list_documents():
                n = count_doc_tree(d)
                if uid in KEEP_DOCS and d.id not in keep:
                    items.append(Item(f"{name}/documents/{d.id}", n, _rdel(db, d)))
                else:
                    kept.append(f"{name}/documents/{d.id} {n} แฟ้ม")
        for col in sorted(set(cols) - set(OLD_COLLECTIONS) - {"summaries", "documents"}):
            kept.append(f"{name}/{col} {count_collection(cols[col])} แฟ้ม (ไม่รู้จัก ไม่แตะ)")
    return items, kept


def plan_test_users(db, uid: Optional[str] = None, include_kept: bool = False):
    """ทุกอย่างใต้ users/test-* (หรือเฉพาะ uid ที่ระบุ) ยกเว้นเอกสารที่เก็บไว้"""
    if uid is not None and not uid.startswith(TEST_PREFIX):
        raise ValueError(f"ลบได้เฉพาะบัญชีทดสอบ (uid ขึ้นต้น {TEST_PREFIX})")
    items: List[Item] = []
    kept: List[str] = []
    for user_ref in db.collection("users").list_documents():
        if not user_ref.id.startswith(TEST_PREFIX) or (uid is not None and user_ref.id != uid):
            continue
        name = f"users/{user_ref.id}"
        keep = set() if include_kept else KEEP_DOCS.get(user_ref.id, set())
        if user_ref.get().exists:
            items.append(Item(f"{name} (แฟ้มข้อมูลบัญชี)", 1, user_ref.delete))
        for coll in user_ref.collections():
            if coll.id == "documents" and keep:
                for d in coll.list_documents():
                    n = count_doc_tree(d)
                    if d.id in keep:
                        kept.append(f"{name}/documents/{d.id} {n} แฟ้ม (เอกสารที่เก็บไว้)")
                    else:
                        items.append(Item(f"{name}/documents/{d.id}", n, _rdel(db, d)))
            else:
                items.append(Item(f"{name}/{coll.id}", count_collection(coll), _rdel(db, coll)))
    return items, kept


def show(items: List[Item], kept: List[str]) -> None:
    print("จะลบ:")
    for it in items:
        print(f"  {it.label:<60} {it.count:>6} แฟ้ม")
    print(f"  รวม {sum(i.count for i in items):,} แฟ้ม ใน {len(items)} รายการ")
    print("ไม่แตะ:")
    for k in kept:
        print(f"  {k}")
    if not kept:
        print("  (ไม่มี)")


def run(db, plan: Callable, delete: bool) -> int:
    items, kept = plan(db)
    show(items, kept)
    if not delete:
        print("\nนับอย่างเดียว ยังไม่ได้ลบอะไร")
        return 0
    print("\nกำลังลบ…")
    for it in items:
        it.delete()
        print(f"  ลบแล้ว {it.label}")
    print("\nนับซ้ำหลังลบ:")
    after, kept_after = plan(db)
    show(after, kept_after)
    return 0 if not after else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["old-data", "test-users"])
    ap.add_argument("--delete", action="store_true", help="ลบจริง (ต้องคู่กับ --confirm ลบ)")
    ap.add_argument("--confirm", default="", help=f"พิมพ์ {CONFIRM_WORD} เพื่อยืนยันการลบ")
    ap.add_argument("--uid", default=None, help="test-users: เฉพาะบัญชีนี้ (ต้องขึ้นต้น test-)")
    ap.add_argument("--include-kept", action="store_true", help="test-users: ลบเอกสารที่เก็บไว้ด้วย")
    args = ap.parse_args(argv)
    if args.delete and args.confirm != CONFIRM_WORD:
        print(f"ลบจริงต้องใส่ --confirm {CONFIRM_WORD}")
        return 2

    from app.shared.config import settings
    from app.db.firebase import init_firebase, get_firestore_db
    init_firebase(settings.FIREBASE_PROJECT_ID, settings.GOOGLE_APPLICATION_CREDENTIALS)
    db = get_firestore_db()
    if db is None:
        print("ต่อ Firestore ไม่ได้")
        return 2
    if args.mode == "old-data":
        return run(db, plan_old_data, args.delete)
    return run(db, lambda d: plan_test_users(d, args.uid, args.include_kept), args.delete)


if __name__ == "__main__":
    sys.exit(main())
