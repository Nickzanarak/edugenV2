"""เทสต์ผลวิเคราะห์จุดอ่อน (app/quiz/analysis.py · 05-plan07-design ข้อ 4)
ฟังก์ชันล้วน ไม่ใช้ DB · ข้อมูลทำมือ

กติกา: ช่วงที่ผิดอย่างน้อย 1 ข้อ = พลาด · ถูกหมด = ทำได้ดี · ใช้การส่งครั้งล่าสุด
ข้อประยุกต์นับเข้าช่วงของมันเอง · เรียงพลาดก่อน (ผิดมากก่อน แล้วเลขก้อน) ต่อด้วยทำได้ดี (เลขก้อน)
"""
from app.quiz import analysis as A


def _q(qid, chunk, answer="ก", qtype="mcq", **kw):
    return {"qid": qid, "type": qtype, "answer": answer, "sourceChunk": chunk, "mode": "source", **kw}


def _sub(no, answers):
    return {"no": no, "score": 0, "total": len(answers), "answers": answers}


def _box(no, start=None, end=None, topics=None):
    return {"no": no, "start": start, "end": end, "topics": topics}


BOXES = [_box(1, 1, 6, {"items": ["ก1", "ก2"]}), _box(2, 7, 14, {"items": ["ข1"]}),
         _box(3, 15, 20, None), _box(4, 21, 30, {"items": ["ง1"]})]


def _by_chunk(result):
    return {r["chunk"]: r for r in result["ranges"]}


def test_one_wrong_is_weak_all_right_is_good():
    qs = [_q("a", 1), _q("b", 1), _q("c", 1), _q("d", 2)]
    out = A.compute(qs, [_sub(1, {"a": "ก", "b": "ข", "c": "ก", "d": "ก"})], BOXES, "pdf")
    r = _by_chunk(out)
    assert r[1]["status"] == "weak" and r[1]["wrong"] == 1 and r[1]["total"] == 3
    assert r[2]["status"] == "good" and r[2]["wrong"] == 0 and r[2]["total"] == 1


def test_sort_weak_by_wrong_desc_then_chunk_then_good_by_chunk():
    qs = [_q("c3", 3), _q("a1", 1), _q("b1", 1), _q("c2", 2), _q("d4", 4)]
    ans = {"c3": "ข", "a1": "ข", "b1": "ข", "c2": "ข", "d4": "ก"}
    out = A.compute(qs, [_sub(1, ans)], BOXES, "pdf")
    assert [r["chunk"] for r in out["ranges"]] == [1, 2, 3, 4]
    assert out["weakCount"] == 3


def test_uses_latest_submit_only():
    qs = [_q("a", 1), _q("b", 2)]
    subs = [_sub(1, {"a": "ข", "b": "ข"}), _sub(2, {"a": "ก", "b": "ก"})]
    out = A.compute(qs, subs, BOXES, "pdf")
    assert out["round"] == 2
    assert all(r["status"] == "good" for r in out["ranges"]) and out["weakCount"] == 0


def test_questions_added_after_last_submit_are_ignored():
    qs = [_q("a", 1), _q("new", 1)]
    out = A.compute(qs, [_sub(1, {"a": "ก"})], BOXES, "pdf")
    assert _by_chunk(out)[1]["total"] == 1


def test_applied_question_counts_in_its_own_chunk():
    applied = _q("x", 2, mode="applied", base={"question": "ต้นฉบับ", "answer": "ก"})
    out = A.compute([applied], [_sub(1, {"x": "ข"})], BOXES, "pdf")
    assert [r["chunk"] for r in out["ranges"]] == [2]
    assert out["ranges"][0]["status"] == "weak"


def test_answer_compare_ignores_case():
    qs = [_q("t", 1, answer="true", qtype="tf")]
    out = A.compute(qs, [_sub(1, {"t": "TRUE"})], BOXES, "pdf")
    assert out["ranges"][0]["status"] == "good"


def test_no_submits_returns_none():
    assert A.compute([_q("a", 1)], [], BOXES, "pdf") is None


def test_label_pdf_text_and_missing_topics():
    assert A.range_label(_box(1, 12, 18), "pdf") == "หน้า 12-18"
    assert A.range_label(_box(1, 7, 7), "pdf") == "หน้า 7"
    assert A.range_label(_box(3, 1, 4), "text") == "ส่วนที่ 3"
    assert A.range_topics(_box(1, topics=None)) == ([], False)
    assert A.range_topics(_box(1, topics={"items": []})) == ([], False)
    five = {"items": ["t1", "t2", "t3", "t4", "t5"]}
    assert A.range_topics(_box(1, topics=five)) == (["t1", "t2", "t3"], True)
    assert A.range_topics(_box(1, topics={"items": ["t1", "t2", "t3"]})) == (["t1", "t2", "t3"], False)


def test_range_fields_from_boxes():
    qs = [_q("a", 1), _q("c", 3), _q("z", 9)]
    out = A.compute(qs, [_sub(1, {"a": "ข", "c": "ข", "z": "ข"})], BOXES, "pdf")
    r = _by_chunk(out)
    assert r[1]["label"] == "หน้า 1-6" and r[1]["topics"] == ["ก1", "ก2"] and r[1]["moreTopics"] is False
    assert r[3]["label"] == "หน้า 15-20" and r[3]["topics"] == []     # ก้อนไม่มีหัวข้อ ไม่พัง
    assert r[9]["label"] == "ส่วนที่ 9"                                 # ไม่มีกล่อง


def test_review_pending_counts_weak_not_done():
    qs = [_q("a", 1), _q("b", 2), _q("c", 3), _q("d", 4)]
    out = A.compute(qs, [_sub(1, {"a": "ข", "b": "ข", "c": "ข", "d": "ก"})], BOXES, "pdf")
    ranges = {"1": {"status": "done"}, "2": {"status": "open"}}
    assert A.review_pending(out, ranges) == 2
    assert A.review_pending(None, {}) == 0
