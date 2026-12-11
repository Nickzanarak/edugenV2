"""ถาม-ตอบแบบใหม่ (app/qa/doc_qa.py + API /documents/{docId}/qa · รอบ จ)
Firestore ปลอม · AI ปลอม · ไม่เสียเงิน

กติกา (ไฟล์ไอเดีย 05 · 01-db-design §6.8 · เจ้าของเลือกแบบ ข รวมคำตอบรอบเก็บตกด้วย AI):
- เลือกเป็น "เรื่อง" (ไม่ใช่ก้อน) ไม่เกิน 3 · เอกสารทางสำรองเลือกได้รอบละ 1 ก้อน
- จำ 5 รอบล่าสุด · คำถามแรกไม่เรียกขั้นเติมคำถาม · ขั้นเติมพัง = ใช้คำถามที่พิมพ์มา
- ด่านเช็กว่าตอบครบ → ขาดก็เก็บตก 1 รอบ จากเรื่องที่ยังไม่ใช้
- ตอบ "ไม่พบ" → ไม่มีเลขหน้า
"""
import pytest

import app.chunking.topic_chunker as tc
import app.db.documents as dd
from app.qa import doc_qa as dq


# ---------------------------------------------------------------- สารบัญเรื่อง

def _page(n, body):
    return f"[หน้า {n}]\n{body}"


def test_topics_cut_from_box_by_page_labels():
    box1 = {"no": 1, "start": 1, "end": 4,
            "groups": [{"start": 1, "end": 2}, {"start": 3, "end": 4}],
            "text": "\n\n".join(_page(i, f"เนื้อหาหน้า {i}") for i in range(1, 5))}
    box2 = {"no": 2, "start": 5, "end": 6, "groups": [{"start": 5, "end": 6}],
            "text": "\n\n".join(_page(i, f"เนื้อหาหน้า {i}") for i in range(5, 7))}
    topics = dq.build_topics([box1, box2], "pdf")
    assert [(t.start, t.end, t.chunk_no) for t in topics] == [(1, 2, 1), (3, 4, 1), (5, 6, 2)]
    assert topics[0].text == "[หน้า 1]\nเนื้อหาหน้า 1\n\n[หน้า 2]\nเนื้อหาหน้า 2"
    assert topics[1].text == "[หน้า 3]\nเนื้อหาหน้า 3\n\n[หน้า 4]\nเนื้อหาหน้า 4"


def test_box_without_groups_is_one_topic():
    box = {"no": 1, "start": 1, "end": 2, "groups": [], "text": _page(1, "ก") + "\n\n" + _page(2, "ข")}
    topics = dq.build_topics([box], "pdf")
    assert [(t.start, t.end) for t in topics] == [(1, 2)]
    assert topics[0].text == box["text"]


def test_typed_text_topics_match_pseudo_pages_of_full_text():
    # ข้อความพิมพ์เอง: กล่องไม่มีป้ายหน้า → แบ่งหน้าจำลองใหม่ในกล่อง ต้องตรงกับหน้าจำลองของทั้งเล่ม
    paras = [f"ย่อหน้าที่ {i} " + "ข" * (300 + (i * 37) % 500) for i in range(60)]
    text = "\n\n".join(paras)
    n = len(tc.pages_from_typed(text))
    raw = ", ".join(f"{i}-{i}" for i in range(1, n + 1))   # หน้าละเรื่อง → เกิน 15 เรื่อง ก้อนต้น ๆ มี 2 เรื่อง
    plan = tc.plan_chunks(text, "text", ask_ai=lambda p: raw)
    assert any(len(c.groups) > 1 for c in plan.chunks)
    rec = dd.build_records(file_name="พิมพ์เอง", source_type="text", text=text, plan=plan)
    boxes = [{**c, "text": dd.unpack_chunk_text(c)} for c in rec["chunks"]]
    topics = dq.build_topics(boxes, "text")

    pages = {p.no: p for p in tc.pages_from_typed(text)}
    expected = [text[pages[s].start:pages[e].end] for s, e in plan.groups]
    assert [t.text for t in topics] == expected


# ---------------------------------------------------------------- อ่านเลขที่ AI เลือก

@pytest.mark.parametrize("raw,total,cap,want", [
    ("2,5", 6, 3, [2, 5]),
    ("2, 2, 3", 6, 3, [2, 3]),
    ("1,2,3,4", 6, 3, [1, 2, 3]),
    ("1,2,3", 6, 1, [1]),
    ("0, 7, 4", 6, 3, [4]),
    # บั๊กเดิม: AI เขียนเลขหน้ามาด้วย โค้ดเดิมอ่านเลขหน้าเป็นเลขก้อน
    ("ก้อน 3 (หน้า 12-15)", 20, 3, [3]),
    ("3, 7 [หน้า 40]", 50, 3, [3, 7]),
    ("หน้า 12", 20, 3, []),
    ("", 5, 3, []),
])
def test_parse_picks(raw, total, cap, want):
    assert dq.parse_picks(raw, total, cap) == want


# ---------------------------------------------------------------- ตอบ "ไม่พบ"

@pytest.mark.parametrize("text,want", [
    ("ไม่พบในเนื้อหาที่ให้มา", True),
    ("  ไม่พบในเนื้อหาที่ให้มาครับ", True),
    ("เซลล์คือหน่วยที่เล็กที่สุด ส่วน DNA ไม่พบในเนื้อหาที่ให้มา", False),
    ("หัวใจมี 4 ห้อง", False),
])
def test_is_not_found(text, want):
    assert dq.is_not_found(text) is want


# ================================================================ ทั้งเส้น (AI ปลอม + Firestore ปลอม)

import json
import re

from fastapi.testclient import TestClient

import app.jobs.job_service as js
from app.main import app
from app.shared.security import get_current_user
from tests.fake_firestore import FakeFirestore, fake_transactional

UID = "test-user"


def _kind(prompt):
    if "คำถามที่เขียนใหม่:" in prompt:
        return "rewrite"
    if "ตอบ (เลขก้อนเท่านั้น):" in prompt:
        return "pick"
    if "คำตอบใหม่:" in prompt:
        return "fill"
    if "จงตรวจว่าคำตอบตอบครบ" in prompt:
        return "check"
    return "answer"


def _sent_pages(prompt):
    body = prompt.split("เนื้อหา:\n", 1)[1]
    return [int(n) for n in re.findall(r"\[หน้า (\d+)\]", body)]


class FakeAI:
    """ตอบตามชนิด prompt · reply[kind] = ข้อความ หรือฟังก์ชัน(prompt) · fail[kind] = พังกี่ครั้งก่อนตอบได้"""

    def __init__(self):
        self.calls = []   # [(kind, prompt, json_mode)]
        self.fail = {}
        self.reply = {
            "rewrite": "ไมโทคอนเดรียอยู่ตรงไหนของเซลล์",
            "pick": "2",
            "check": json.dumps({"missing": []}),
            "answer": lambda p: f"คำตอบจากหน้า {_sent_pages(p)[0]}\n[หน้าอ้างอิง: {_sent_pages(p)[0]}]",
            "fill": lambda p: f"คำตอบรวม\n[หน้าอ้างอิง: {_sent_pages(p)[0]}]",
        }

    def __call__(self, prompt, label, *, json_mode=False, timeout=None, temperature=None):
        kind = _kind(prompt)
        self.calls.append((kind, prompt, json_mode))
        if self.fail.get(kind, 0) > 0:
            self.fail[kind] -= 1
            raise TimeoutError("AI ปลอมหมดเวลา")
        r = self.reply[kind]
        return r(prompt) if callable(r) else r

    def count(self, kind):
        return sum(1 for k, _, _ in self.calls if k == kind)

    def prompts(self, kind):
        return [p for k, p, _ in self.calls if k == kind]


def _pdf_text(n_pages, chars_per_page=1200):
    return "\n\n".join(f"[หน้า {i}]\n" + (f"p{i} " + "ก" * chars_per_page)[:chars_per_page]
                       for i in range(1, n_pages + 1))


def _make_doc(text=None, source_type="pdf", raw="1-6, 7-14, 15-20"):
    text = text or _pdf_text(20)
    plan = tc.plan_chunks(text, source_type, ask_ai=lambda p: raw)
    rec = dd.build_records(file_name="เล่ม.pdf", source_type=source_type, text=text, plan=plan)
    return dd.create_document(UID, rec)


@pytest.fixture
def env(monkeypatch):
    db = FakeFirestore()
    ai = FakeAI()
    monkeypatch.setattr(dd, "_get_db", lambda: db)
    monkeypatch.setattr(js, "_transactional", fake_transactional)
    monkeypatch.setattr(dq, "_complete", ai)
    return db, ai


def _qa_docs(db, doc_id):
    return [s.to_dict() for s in db.collection("users").document(UID).collection("documents")
            .document(doc_id).collection("qa").stream()]


def test_first_question_picks_topic_answers_and_saves(env):
    db, ai = env
    doc = _make_doc()
    out = dq.ask(UID, doc, "หัวใจมีกี่ห้อง")

    assert ai.count("rewrite") == 0                       # คำถามแรกไม่เติม
    pick = ai.prompts("pick")[0]
    assert "[ก้อน 1] (หน้า 1-6)" in pick and "[ก้อน 3] (หน้า 15-20)" in pick
    assert "ไม่เกิน 3 ก้อน" in pick and "คำถาม: หัวใจมีกี่ห้อง" in pick
    answer = ai.prompts("answer")[0]
    assert _sent_pages(answer) == list(range(7, 15))      # ส่งเนื้อหาเต็มของเรื่องที่ 2
    assert "บทสนทนาก่อนหน้า" not in answer
    assert ai.count("check") == 1 and ai.calls[-1][2] is True   # ด่านเช็กขอ JSON

    assert out["question"] == "หัวใจมีกี่ห้อง" and out["answer"] == "คำตอบจากหน้า 7"
    assert out["source"] == "หน้า 7" and out["id"] and out["createdAt"]
    saved = _qa_docs(db, doc)
    assert len(saved) == 1
    assert saved[0]["standalone"] == "" and saved[0]["pickedRanges"] == [{"start": 7, "end": 14}]
    assert saved[0]["extraRanges"] == [] and saved[0]["filledMissing"] is False
    cover = dd.get_cover(UID, doc)
    assert cover["qaCount"] == 1 and cover["status"] == "active"


def test_follow_up_rewrites_with_history_then_answers_with_history(env):
    db, ai = env
    doc = _make_doc()
    dq.ask(UID, doc, "ไมโทคอนเดรียคืออะไร")
    out = dq.ask(UID, doc, "แล้วมันอยู่ตรงไหน")

    rewrite = ai.prompts("rewrite")[0]
    assert "ถาม: ไมโทคอนเดรียคืออะไร\nตอบ: คำตอบจากหน้า 7" in rewrite
    assert "คำถามใหม่: แล้วมันอยู่ตรงไหน" in rewrite
    assert "คำถาม: ไมโทคอนเดรียอยู่ตรงไหนของเซลล์" in ai.prompts("pick")[1]   # เลือกเรื่องด้วยคำถามที่เติมแล้ว
    answer = ai.prompts("answer")[1]
    assert "บทสนทนาก่อนหน้า:\nถาม: ไมโทคอนเดรียคืออะไร" in answer
    assert answer.rstrip().endswith("คำถาม: แล้วมันอยู่ตรงไหน\nตอบ:")         # ตอบด้วยคำถามที่พิมพ์
    assert "คำถาม: ไมโทคอนเดรียอยู่ตรงไหนของเซลล์" in ai.prompts("check")[1]
    saved = {d["question"]: d for d in _qa_docs(db, doc)}
    assert saved["แล้วมันอยู่ตรงไหน"]["standalone"] == "ไมโทคอนเดรียอยู่ตรงไหนของเซลล์"
    assert out["question"] == "แล้วมันอยู่ตรงไหน"


def test_history_is_last_5_rounds_old_to_new(env):
    db, ai = env
    doc = _make_doc()
    for i in range(7):
        dq.ask(UID, doc, f"คำถามที่ {i}")
    last = ai.prompts("answer")[-1]
    convo = last.split("บทสนทนาก่อนหน้า:\n", 1)[1]
    asked = re.findall(r"^ถาม: คำถามที่ (\d)", convo, flags=re.M)
    assert asked == ["1", "2", "3", "4", "5"]


def test_rewrite_failure_uses_typed_question(env):
    db, ai = env
    doc = _make_doc()
    dq.ask(UID, doc, "ข้อแรก")
    ai.fail["rewrite"] = 5
    out = dq.ask(UID, doc, "ข้อสอง")
    assert "คำถาม: ข้อสอง" in ai.prompts("pick")[1]
    assert out["answer"] == "คำตอบจากหน้า 7"
    assert {d["question"]: d["standalone"] for d in _qa_docs(db, doc)}["ข้อสอง"] == ""


def test_not_found_answer_has_no_source(env):
    db, ai = env
    doc = _make_doc()
    ai.reply["answer"] = "ไม่พบในเนื้อหาที่ให้มา\n[หน้าอ้างอิง: 8]"
    ai.reply["check"] = json.dumps({"missing": []})
    out = dq.ask(UID, doc, "ดาวอังคารมีดวงจันทร์กี่ดวง")
    assert out["answer"] == "ไม่พบในเนื้อหาที่ให้มา" and out["source"] == ""


def test_missing_point_fills_from_unused_topics_and_merges(env):
    db, ai = env
    doc = _make_doc()
    ai.reply["answer"] = lambda p: "เรื่องแรกตอบแล้ว ส่วน DNA ไม่พบในเนื้อหาที่ให้มา\n[หน้าอ้างอิง: 8]"
    ai.reply["check"] = json.dumps({"missing": ["DNA อยู่ตรงไหน"]})
    out = dq.ask(UID, doc, "เซลล์คืออะไร และ DNA อยู่ตรงไหน")

    fill_pick = ai.prompts("pick")[1]
    assert "[ก้อน 1] (หน้า 1-6)" in fill_pick and "[ก้อน 2] (หน้า 15-20)" in fill_pick   # เฉพาะเรื่องที่ยังไม่ใช้
    assert "หน้า 7-14" not in fill_pick and "คำถาม: DNA อยู่ตรงไหน" in fill_pick
    fill = ai.prompts("fill")[0]
    assert _sent_pages(fill) == list(range(15, 21))
    assert "คำตอบเดิม:\nเรื่องแรกตอบแล้ว ส่วน DNA ไม่พบในเนื้อหาที่ให้มา" in fill
    assert "ประเด็นที่ขาด:\n- DNA อยู่ตรงไหน" in fill

    assert out["answer"] == "คำตอบรวม" and out["source"] == "หน้า 8, 15"
    saved = _qa_docs(db, doc)[0]
    assert saved["filledMissing"] is True and saved["extraRanges"] == [{"start": 15, "end": 20}]
    assert ai.count("check") == 1                          # เก็บตกแค่ 1 รอบ


def test_fill_that_finds_nothing_keeps_first_answer(env):
    db, ai = env
    doc = _make_doc()
    ai.reply["answer"] = "เรื่องแรกตอบแล้ว\n[หน้าอ้างอิง: 8]"
    ai.reply["check"] = json.dumps({"missing": ["DNA อยู่ตรงไหน"]})
    ai.reply["fill"] = "ไม่พบในเนื้อหาที่ให้มา"
    out = dq.ask(UID, doc, "เซลล์คืออะไร และ DNA อยู่ตรงไหน")
    assert out["answer"] == "เรื่องแรกตอบแล้ว" and out["source"] == "หน้า 8"


def test_check_or_fill_failure_keeps_first_answer(env):
    db, ai = env
    doc = _make_doc()
    ai.fail["check"] = 5
    assert dq.ask(UID, doc, "ก")["answer"] == "คำตอบจากหน้า 7"
    ai.reply["check"] = json.dumps({"missing": ["ข"]})
    ai.fail["fill"] = 5
    out = dq.ask(UID, doc, "ข")
    assert out["answer"] == "คำตอบจากหน้า 7"
    assert {d["question"]: d["filledMissing"] for d in _qa_docs(db, doc)}["ข"] is False


def test_single_topic_document_sends_everything_without_pick_or_check(env):
    db, ai = env
    doc = _make_doc(_pdf_text(2))                    # น้อยกว่า 3 หน้า = ทางสำรอง 1 ก้อน 1 เรื่อง
    out = dq.ask(UID, doc, "มีอะไรบ้าง")
    assert ai.count("pick") == 0 and ai.count("check") == 0
    assert _sent_pages(ai.prompts("answer")[0]) == [1, 2]
    assert out["source"] == "หน้า 1"


def _make_fallback_doc(n_pages, per_chunk):
    """เอกสารทางสำรองหลายก้อน (ของจริงเกิดกับเล่มเกิน 300 หน้า · เทสต์ย่อเหลือก้อนละ per_chunk หน้า)"""
    text = _pdf_text(n_pages)
    pages = tc.split_pages(text, "pdf")
    groups = tc.fallback_groups(pages, per_chunk)
    chunks = []
    for s, e in groups:
        ps = [p for p in pages if s <= p.no <= e]
        chunks.append(tc.Chunk(no=len(chunks) + 1, start=s, end=e, groups=[(s, e)],
                               text=text[ps[0].start:ps[-1].end]))
    plan = tc.ChunkPlan(method="fallback", ai_raw="", groups=groups, chunks=chunks, page_count=n_pages)
    rec = dd.build_records(file_name="เล่มหนา.pdf", source_type="pdf", text=text, plan=plan)
    return dd.create_document(UID, rec)


def test_fallback_document_picks_one_chunk_per_round(env):
    db, ai = env
    doc = _make_fallback_doc(15, 5)                     # ทางสำรอง 3 ก้อน (1 ก้อน = 1 เรื่อง)
    ai.reply["pick"] = "2,3"
    ai.reply["check"] = json.dumps({"missing": ["อีกเรื่อง"]})
    dq.ask(UID, doc, "ถามสองเรื่อง")
    assert all("ไม่เกิน 1 ก้อน" in p for p in ai.prompts("pick"))
    assert _sent_pages(ai.prompts("answer")[0]) == list(range(6, 11))   # ได้ก้อนเดียว
    assert len(_sent_pages(ai.prompts("fill")[0])) == 5                 # เก็บตกก็ก้อนเดียว


def test_pick_failure_falls_back_to_first_topic(env):
    db, ai = env
    doc = _make_doc()
    ai.fail["pick"] = 5
    dq.ask(UID, doc, "ก")
    assert _sent_pages(ai.prompts("answer")[0])[0] == 1


def test_page_outside_sent_content_falls_back_to_topic_range(env):
    db, ai = env
    doc = _make_doc()
    ai.reply["answer"] = "คำตอบ\n[หน้าอ้างอิง: 99]"
    assert dq.ask(UID, doc, "ก")["source"] == "หน้า 7-14"


def test_typed_text_never_shows_pages(env):
    db, ai = env
    paras = [f"ย่อหน้าที่ {i} " + "ข" * 700 for i in range(12)]
    doc = _make_doc("\n\n".join(paras), source_type="text", raw="1-2, 3-4, 5-6")
    ai.reply["answer"] = "คำตอบ"
    assert dq.ask(UID, doc, "ก")["source"] == ""


def test_answer_failure_saves_nothing(env):
    db, ai = env
    doc = _make_doc()
    ai.fail["answer"] = 2
    with pytest.raises(dq.QAError) as e:
        dq.ask(UID, doc, "ก")
    assert e.value.code == "ai_failed" and e.value.status == 502
    assert _qa_docs(db, doc) == [] and "qaCount" not in dd.get_cover(UID, doc)


def test_answer_retries_once(env):
    db, ai = env
    doc = _make_doc()
    ai.fail["answer"] = 1
    assert dq.ask(UID, doc, "ก")["answer"] == "คำตอบจากหน้า 7"


def test_no_time_left_skips_fill(env, monkeypatch):
    db, ai = env
    doc = _make_doc()
    monkeypatch.setattr(dq, "FILL_MIN_LEFT", 10_000)
    ai.reply["check"] = json.dumps({"missing": ["ข"]})
    dq.ask(UID, doc, "ก")
    assert ai.count("fill") == 0


def test_bad_questions_and_missing_document(env):
    db, ai = env
    doc = _make_doc()
    for q, code in [("   ", "question_empty"), ("ก" * 2001, "question_too_long")]:
        with pytest.raises(dq.QAError) as e:
            dq.ask(UID, doc, q)
        assert e.value.code == code and e.value.status == 400
    with pytest.raises(dq.QAError) as e:
        dq.ask(UID, "no-such-doc", "ก")
    assert e.value.code == "not_found" and e.value.status == 404
    assert ai.calls == []


def test_list_old_to_new_public_fields_only(env):
    db, ai = env
    doc = _make_doc()
    for q in ["หนึ่ง", "สอง", "สาม"]:
        dq.ask(UID, doc, q)
    items = dq.list_items(UID, doc)["items"]
    assert [i["question"] for i in items] == ["หนึ่ง", "สอง", "สาม"]
    assert set(items[0]) == {"id", "question", "answer", "source", "createdAt"}


# ---------------------------------------------------------------- API

@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = lambda: UID
    yield TestClient(app)
    app.dependency_overrides.pop(get_current_user, None)


def test_api_round_trip(env, client):
    db, ai = env
    doc = _make_doc()
    r = client.post(f"/documents/{doc}/qa", json={"question": "หัวใจมีกี่ห้อง"})
    assert r.status_code == 200
    assert r.json()["answer"] == "คำตอบจากหน้า 7" and r.json()["source"] == "หน้า 7"
    r = client.get(f"/documents/{doc}/qa")
    assert r.status_code == 200 and [i["question"] for i in r.json()["items"]] == ["หัวใจมีกี่ห้อง"]


def test_api_errors(env, client):
    db, ai = env
    doc = _make_doc()
    r = client.post(f"/documents/{doc}/qa", json={"question": ""})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "question_empty"
    r = client.post(f"/documents/{doc}/qa", json={})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_request"
    r = client.get("/documents/nope/qa")
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"
    ai.fail["answer"] = 2
    r = client.post(f"/documents/{doc}/qa", json={"question": "ก"})
    assert r.status_code == 502 and r.json()["detail"]["code"] == "ai_failed"


def test_cover_view_shows_qa_count(env, client):
    db, ai = env
    doc = _make_doc()
    assert client.get(f"/documents/{doc}").json()["qaCount"] == 0
    client.post(f"/documents/{doc}/qa", json={"question": "ก"})
    assert client.get(f"/documents/{doc}").json()["qaCount"] == 1


# ---------------------------------------------------------------- เจอในเทสต์จริง (bio · Luna 2026-12-10)

def test_page_line_without_numbers_is_removed(env):
    # Luna เขียน "[หน้าอ้างอิง: ไม่มี]" ตอนหาไม่เจอ · ตัวแยกเดิมรับแค่ตัวเลข จึงค้างอยู่ในคำตอบ
    db, ai = env
    doc = _make_doc()
    ai.reply["answer"] = "ไม่พบในเนื้อหาที่ให้มาว่าดาวอังคารมีดวงจันทร์กี่ดวง\n\n[หน้าอ้างอิง: ไม่มี]"
    out = dq.ask(UID, doc, "ดาวอังคารมีดวงจันทร์กี่ดวง")
    assert out["answer"] == "ไม่พบในเนื้อหาที่ให้มาว่าดาวอังคารมีดวงจันทร์กี่ดวง" and out["source"] == ""


def test_fill_not_found_keeps_first_not_found_answer(env):
    # รอบแรกไม่พบ รอบเก็บตกก็ไม่พบ → ใช้คำตอบรอบแรก (ไม่ใช้คำที่ AI เขียนใหม่)
    db, ai = env
    doc = _make_doc()
    ai.reply["answer"] = "ไม่พบในเนื้อหาที่ให้มา"
    ai.reply["check"] = json.dumps({"missing": ["ดาวอังคารมีดวงจันทร์กี่ดวง"]})
    ai.reply["fill"] = "ไม่พบในเนื้อหาที่ให้มาว่าดาวอังคารมีดวงจันทร์กี่ดวง\n\n[หน้าอ้างอิง: ไม่มี]"
    out = dq.ask(UID, doc, "ดาวอังคารมีดวงจันทร์กี่ดวง")
    assert out["answer"] == "ไม่พบในเนื้อหาที่ให้มา" and out["source"] == ""
