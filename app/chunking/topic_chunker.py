"""แบ่งก้อนแบบใหม่ (รอบ ข · ตาม docs/redesign/01b-chunk-design.md และไฟล์ไอเดีย 01)

ใช้ครั้งเดียวตอนอัปโหลด ผลเก็บลงกล่องก้อนตลอดอายุเอกสาร

ลำดับ:
1. ตัดเป็นรายหน้า: PDF ใช้ป้าย [หน้า N] · ข้อความพิมพ์เองตัดเป็นหน้าจำลองราว 1,500 ตัวอักษร
2. น้อยกว่า 3 หน้า → ทางสำรอง · ไม่งั้นถาม AI หาช่วงเรื่อง (prompt เดิมทุกตัวอักษร) ล้ม/แปลงไม่ได้ ลองใหม่ 1 ครั้ง
3. ซ่อมคำตอบ: หน้าที่ AI ข้าม (หัว กลาง ท้าย) = เรื่องใหม่ 1 เรื่อง · ไม่จำกัดจำนวนเรื่อง
4. เรื่องสั้นกว่า 1,000 ตัวอักษร รวมกับเรื่องข้างเคียงที่เล็กกว่า
5. ไม่เกิน 15 เรื่อง = 1 เรื่อง 1 ก้อน · เกิน = รวมเรื่องติดกันจากหน้าแรก ก้อนละ ⌊N/15⌋ เศษไว้ก้อนต้น
6. ทางสำรอง: ไม่เกิน 300 หน้า = 1 ก้อน · เกิน = ceil(หน้า/300) ก้อนเท่า ๆ กัน
7. ตัวกันพัง: ก้อนไหนเกินราว 250,000 โทเคน ผ่าครึ่งตรงขอบหน้าซ้ำจนผ่าน (เกิน 15 ก้อนได้)

เนื้อหาก้อน = ข้อความต้นฉบับช่วงนั้นตรงทุกตัวอักษร (PDF มีป้าย [หน้า N] อยู่แล้ว · ข้อความพิมพ์เองไม่มีป้าย)
"""
import math
import re
import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

from app.chunking.chunking import _PAGE_RE, build_page_index

CHUNKING_VERSION = 1
MIN_PAGES_FOR_AI = 3          # น้อยกว่านี้ไม่ถาม AI
AI_ATTEMPTS = 2               # ถาม 1 ครั้ง + ลองใหม่ 1 ครั้ง
MAX_CHUNKS = 15               # จำนวนก้อนปกติสูงสุด
MIN_TOPIC_CHARS = 1000        # เรื่องสั้นกว่านี้รวมกับเรื่องข้างเคียง
PSEUDO_PAGE_CHARS = 1500      # ความยาวหน้าจำลองของข้อความพิมพ์เอง
FALLBACK_PAGES_PER_CHUNK = 300
TOKEN_GUARD = 250_000         # ก้อนเกินนี้ผ่าครึ่ง
CHARS_PER_TOKEN = 2.15        # อัตราภาษาไทย (ใช้กับทุกภาษา: อังกฤษจึงผ่าเร็วกว่าจำเป็นนิดหน่อย แต่ไม่มีทางเกิน)


@dataclass
class Page:
    no: int      # เลขหน้า (PDF = เลขในป้าย · พิมพ์เอง = หน้าจำลอง 1, 2, 3, ...)
    start: int   # ตำแหน่งตัวอักษรเริ่ม ในข้อความเต็ม
    end: int     # ตำแหน่งตัวอักษรจบ (ไม่รวม)
    body: str    # เนื้อหาไม่รวมป้าย ใช้ทำสารบัญย่อและนับความยาวเรื่อง


@dataclass
class Chunk:
    no: int
    start: int                      # หน้าแรกของก้อน
    end: int                        # หน้าสุดท้ายของก้อน
    groups: List[Tuple[int, int]]   # ช่วงหน้าของแต่ละเรื่องในก้อน
    text: str


@dataclass
class ChunkPlan:
    method: str                          # "topic" หรือ "fallback"
    ai_raw: str                          # ข้อความดิบที่ AI ตอบ ("" ถ้าไม่ได้ถาม หรือถามไม่สำเร็จ)
    groups: List[Tuple[int, int]]        # ช่วงเรื่องหลังซ่อม (ทางสำรอง = ช่วงของแต่ละก้อนสำรอง)
    chunks: List[Chunk]
    page_count: int
    version: int = CHUNKING_VERSION
    ai_attempts: int = 0                 # ถาม AI ไปกี่ครั้ง (ไว้ดู log / เทสต์)
    notes: List[str] = field(default_factory=list)


# ---------------------------------------------------------------- 1. รายหน้า

def pages_from_labeled(text: str) -> List[Page]:
    """PDF: ตัดตามป้าย [หน้า N] · ข้อความก่อนป้ายแรกไปอยู่กับหน้าแรก · หน้าว่างข้าม"""
    matches = list(_PAGE_RE.finditer(text))
    if not matches:
        return pages_from_typed(text)
    pages: List[Page] = []
    for i, m in enumerate(matches):
        start = 0 if i == 0 else m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        lead = text[:m.start()].strip() if i == 0 else ""
        body = text[m.end():end].strip()
        if lead:
            body = (lead + "\n\n" + body).strip()
        if not body:
            continue
        end = start + len(text[start:end].rstrip())
        pages.append(Page(no=int(m.group(1)), start=start, end=end, body=body))
    return pages


_PARA_SEP = re.compile(r"\n[ \t\r]*\n\s*")


def _split_long(text: str, start: int, end: int, limit: int) -> List[Tuple[int, int]]:
    """ย่อหน้ายาวเกิน limit: ตัดตรงช่องว่างสุดท้ายก่อนถึง limit (ไม่มีช่องว่าง = ตัดที่ limit)"""
    out: List[Tuple[int, int]] = []
    pos = start
    while end - pos > limit:
        window = text[pos:pos + limit]
        cut = max(window.rfind(" "), window.rfind("\n"), window.rfind("\t"))
        cut = pos + cut if cut > 0 else pos + limit
        out.append((pos, cut))
        pos = cut
        while pos < end and text[pos].isspace():
            pos += 1
    if pos < end:
        out.append((pos, end))
    return out


def pages_from_typed(text: str, size: int = PSEUDO_PAGE_CHARS) -> List[Page]:
    """ข้อความพิมพ์เอง: หน้าจำลองราว size ตัวอักษร ตัดตรงขอบย่อหน้า ย่อหน้ายาวเกินค่อยตัดตรงช่องว่าง"""
    # ช่วงของแต่ละย่อหน้า (ตำแหน่งในข้อความเดิม)
    units: List[Tuple[int, int]] = []
    pos = 0
    for m in list(_PARA_SEP.finditer(text)) + [None]:
        seg_end = m.start() if m else len(text)
        seg = text[pos:seg_end]
        s = pos + (len(seg) - len(seg.lstrip()))
        e = pos + len(seg.rstrip())
        if e > s:
            units.extend(_split_long(text, s, e, size))
        if m:
            pos = m.end()

    # รวมย่อหน้าติดกันเป็นหน้า ไม่ให้เกิน size
    pages: List[Page] = []
    cur: Optional[Tuple[int, int]] = None
    for s, e in units:
        if cur and e - cur[0] <= size:
            cur = (cur[0], e)
        else:
            if cur:
                pages.append(cur)  # type: ignore[arg-type]
            cur = (s, e)
    if cur:
        pages.append(cur)  # type: ignore[arg-type]
    return [Page(no=i + 1, start=s, end=e, body=text[s:e]) for i, (s, e) in enumerate(pages)]  # type: ignore[misc]


def split_pages(text: str, source_type: str) -> List[Page]:
    return pages_from_labeled(text) if source_type == "pdf" else pages_from_typed(text)


# ---------------------------------------------------------------- 2. ถาม AI

def topic_prompt(index_text: str) -> str:
    """prompt หาช่วงเรื่อง · ต้องตรงกับ chunking.detect_topic_groups ทุกตัวอักษร (มีเทสต์เทียบ)"""
    return f"""
ด้านล่างคือสารบัญย่อของเอกสาร แสดงเนื้อหาต้นหน้าของแต่ละหน้า
จงระบุว่า "หน้าไหนถึงหน้าไหนเป็นเรื่องเดียวกัน" โดยแบ่งตามการเปลี่ยนหัวข้อ/เรื่อง

กติกา:
- ตอบเป็นช่วงหน้าเท่านั้น คั่นด้วยจุลภาค เช่น: 1-6, 7-11, 12-17, 18-19
- ต้องครอบคลุมทุกหน้าตั้งแต่หน้าแรกถึงหน้าสุดท้าย ห้ามข้ามหน้า ห้ามซ้อนกัน
- เรื่องที่มีหน้าเดียวก็ให้เป็นกลุ่มของตัวเอง เช่น 23-23
- ห้ามอธิบายอะไรเพิ่ม ตอบเฉพาะช่วงหน้า

สารบัญย่อ:
{index_text}

ตอบ (ช่วงหน้าเท่านั้น):
"""


def _ask_ai_default(prompt: str) -> str:
    from app.shared.config import settings
    from app.shared import ai_service
    r = ai_service.client.chat.completions.create(
        model=settings.AI_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    return (r.choices[0].message.content or "").strip()


# ---------------------------------------------------------------- 3. ซ่อมคำตอบ

def parse_topic_ranges(raw: str, page_nos: List[int]) -> Optional[List[Tuple[int, int]]]:
    """แปลงคำตอบ AI เช่น '1-10, 15-20' เป็นช่วงเรื่องที่ครบทุกหน้า

    - หน้าที่ข้าม (หัว กลาง ท้าย) = เรื่องใหม่ 1 เรื่อง เช่น 1-10, 15-20 → 1-10, 11-14, 15-20
    - กลับด้านแก้ให้ · เกินขอบตัดให้อยู่ในเล่ม · ซ้อนกันตัดส่วนที่ซ้อนออก
    - ช่วงที่ไม่มีหน้าจริงอยู่เลยทิ้ง · ขอบของช่วงขยับให้ตรงหน้าที่มีจริง
    คืน None ถ้าไม่เจอช่วงที่ใช้ได้เลย
    """
    if not raw or not page_nos:
        return None
    pairs = re.findall(r"(\d+)\s*[-–]\s*(\d+)", raw)
    if not pairs:
        return None
    lo_all, hi_all = min(page_nos), max(page_nos)

    ranges: List[Tuple[int, int]] = []
    for a, b in pairs:
        s, e = int(a), int(b)
        if s > e:
            s, e = e, s
        s, e = max(s, lo_all), min(e, hi_all)
        if s <= e:
            ranges.append((s, e))
    if not ranges:
        return None
    ranges.sort()

    covered: List[Tuple[int, int]] = []
    cursor = lo_all
    for s, e in ranges:
        if e < cursor:
            continue                          # ซ้อนกับช่วงก่อนหน้าทั้งช่วง
        s = max(s, cursor)
        if s > cursor:
            covered.append((cursor, s - 1))   # หน้าที่ข้าม = เรื่องใหม่
        covered.append((s, e))
        cursor = e + 1
    if cursor <= hi_all:
        covered.append((cursor, hi_all))      # หน้าท้ายที่ข้าม

    # ขยับขอบให้ตรงหน้าที่มีจริง ทิ้งช่วงที่ไม่มีหน้าจริง (PDF ที่หน้าว่างถูกข้าม)
    existing = sorted(set(page_nos))
    out: List[Tuple[int, int]] = []
    for s, e in covered:
        inside = [p for p in existing if s <= p <= e]
        if inside:
            out.append((inside[0], inside[-1]))
    return out or None


# ---------------------------------------------------------------- 4–5. เรื่องจิ๋ว + จัดลงก้อน

def _pages_in(pages: List[Page], s: int, e: int) -> List[Page]:
    return [p for p in pages if s <= p.no <= e]


def _topic_chars(pages: List[Page], g: Tuple[int, int]) -> int:
    return sum(len(p.body) for p in _pages_in(pages, *g))


def merge_tiny_topics(groups: List[Tuple[int, int]], pages: List[Page],
                      min_chars: int = MIN_TOPIC_CHARS) -> List[Tuple[int, int]]:
    """เรื่องสั้นกว่า min_chars รวมกับเรื่องข้างเคียงที่เล็กกว่า (ทำเรื่องที่เล็กที่สุดก่อน ซ้ำจนไม่เหลือ)"""
    groups = list(groups)
    while len(groups) > 1:
        sizes = [_topic_chars(pages, g) for g in groups]
        tiny = [i for i, n in enumerate(sizes) if n < min_chars]
        if not tiny:
            break
        i = min(tiny, key=lambda k: (sizes[k], k))
        if i == 0:
            j = 1
        elif i == len(groups) - 1:
            j = i - 1
        else:
            j = i - 1 if sizes[i - 1] <= sizes[i + 1] else i + 1
        a, b = min(i, j), max(i, j)
        groups[a] = (groups[a][0], groups[b][1])
        groups.pop(b)
    return groups


def bundle_topics(groups: List[Tuple[int, int]], max_chunks: int = MAX_CHUNKS) -> List[List[Tuple[int, int]]]:
    """จัดเรื่องลงก้อน: ไม่เกิน max_chunks = เรื่องละก้อน · เกิน = ก้อนละ ⌊N/max⌋ เรื่อง เศษไว้ก้อนต้น"""
    n = len(groups)
    if n <= max_chunks:
        return [[g] for g in groups]
    base, extra = divmod(n, max_chunks)
    out, pos = [], 0
    for k in range(max_chunks):
        take = base + (1 if k < extra else 0)
        out.append(groups[pos:pos + take])
        pos += take
    return out


def fallback_groups(pages: List[Page], per_chunk: int = FALLBACK_PAGES_PER_CHUNK) -> List[Tuple[int, int]]:
    """ทางสำรอง: ไม่เกิน per_chunk หน้า = 1 ก้อน · เกิน = ceil(หน้า/per_chunk) ก้อน จำนวนหน้าเท่า ๆ กัน (เศษไว้ก้อนต้น)"""
    n = len(pages)
    k = max(1, math.ceil(n / per_chunk))
    base, extra = divmod(n, k)
    out, pos = [], 0
    for i in range(k):
        take = base + (1 if i < extra else 0)
        seg = pages[pos:pos + take]
        out.append((seg[0].no, seg[-1].no))
        pos += take
    return out


# ---------------------------------------------------------------- 7. ตัวกันพัง

def estimate_tokens(chars: int) -> float:
    return chars / CHARS_PER_TOKEN


def _clip_groups(groups: List[Tuple[int, int]], s: int, e: int) -> List[Tuple[int, int]]:
    return [(max(a, s), min(b, e)) for a, b in groups if b >= s and a <= e]


def _guard_split(pages: List[Page], groups: List[Tuple[int, int]], text: str,
                 token_limit: int) -> List[Tuple[List[Page], List[Tuple[int, int]]]]:
    """ก้อนเกิน token_limit ผ่าครึ่งตรงขอบหน้า (ใกล้กึ่งกลางตัวอักษรที่สุด) ซ้ำจนผ่าน · หน้าเดียวผ่าไม่ได้"""
    chars = pages[-1].end - pages[0].start
    if estimate_tokens(chars) <= token_limit or len(pages) < 2:
        return [(pages, groups)]
    mid = pages[0].start + chars / 2
    cut = min(range(1, len(pages)), key=lambda k: abs(pages[k].start - mid))
    left, right = pages[:cut], pages[cut:]
    return (_guard_split(left, _clip_groups(groups, left[0].no, left[-1].no), text, token_limit)
            + _guard_split(right, _clip_groups(groups, right[0].no, right[-1].no), text, token_limit))


# ---------------------------------------------------------------- รวมทุกขั้น

def plan_chunks(text: str, source_type: str,
                ask_ai: Optional[Callable[[str], str]] = None,
                token_limit: int = TOKEN_GUARD) -> ChunkPlan:
    """แบ่งเอกสารทั้งเล่มเป็นก้อน · source_type = "pdf" หรือ "text" · ask_ai ใส่ตัวปลอมได้ในเทสต์"""
    pages = split_pages(text, source_type)
    if not pages:
        raise ValueError("ไม่มีเนื้อหาให้แบ่ง")
    ask = ask_ai or _ask_ai_default

    method, ai_raw, attempts = "fallback", "", 0
    groups: Optional[List[Tuple[int, int]]] = None
    notes: List[str] = []

    if len(pages) >= MIN_PAGES_FOR_AI:
        prompt = topic_prompt(build_page_index([(p.no, p.body) for p in pages]))
        t0 = time.perf_counter()
        for attempt in range(1, AI_ATTEMPTS + 1):
            attempts = attempt
            try:
                ai_raw = ask(prompt)
            except Exception as e:
                ai_raw = ""
                notes.append(f"ครั้งที่ {attempt}: {type(e).__name__}")
                continue
            groups = parse_topic_ranges(ai_raw, [p.no for p in pages])
            if groups:
                method = "topic"
                break
            notes.append(f"ครั้งที่ {attempt}: แปลงคำตอบไม่ได้")
        print(f"[TIME] {'chunk: topic (new)':<22} {time.perf_counter() - t0:7.2f}s "
              f"| {len(pages)} หน้า, ถาม {attempts} ครั้ง, {method}", flush=True)

    if method == "topic":
        groups = merge_tiny_topics(groups, pages)  # type: ignore[arg-type]
        bundles = bundle_topics(groups)
    else:
        groups = fallback_groups(pages)
        bundles = [[g] for g in groups]

    # สร้างก้อน แล้วผ่านตัวกันพัง
    chunks: List[Chunk] = []
    for bundle in bundles:
        cpages = _pages_in(pages, bundle[0][0], bundle[-1][1])
        for seg_pages, seg_groups in _guard_split(cpages, bundle, text, token_limit):
            chunks.append(Chunk(
                no=len(chunks) + 1,
                start=seg_pages[0].no,
                end=seg_pages[-1].no,
                groups=seg_groups,
                text=text[seg_pages[0].start:seg_pages[-1].end],
            ))

    return ChunkPlan(method=method, ai_raw=ai_raw, groups=list(groups), chunks=chunks,
                     page_count=len(pages), ai_attempts=attempts, notes=notes)
