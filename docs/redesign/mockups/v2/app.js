/* ส่วนที่ทุกหน้าใช้ร่วมกัน: ไอคอน สลับสถานะ ข้อความลอย (เฉพาะภาพตัวอย่าง) */
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ไอคอนเส้น วาดเอง ไม่ใช้อีโมจิ */
const ICONS = {
  sum:  '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 12h6M10 16h6"/>',
  quiz: '<rect x="3.5" y="3.5" width="17" height="17" rx="3.5"/><path d="m8 12.5 3 3 5-6.5"/>',
  qa:   '<path d="M4 5h16v11H10l-6 4.5z"/><path d="M8.5 10.5h.01M12 10.5h.01M15.5 10.5h.01" stroke-width="3.2"/>',
  note: '<path d="M4 20h4L19.5 8.5l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
  back: '<path d="m14.5 6-6 6 6 6"/>',
  next: '<path d="m9.5 6 6 6-6 6"/>',
  down: '<path d="m6 9.5 6 6 6-6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  upload:'<path d="M12 15V4.5M7.5 9 12 4.5 16.5 9"/><path d="M4.5 14.5V19.5h15v-5"/>',
  check:'<path d="M4.5 12.5l5 5L19.5 7"/>',
  x:    '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
  find: '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2M8.5 11h5"/>',
  save: '<path d="M6.5 3.5h11v17l-5.5-3.8-5.5 3.8z"/>',
  more: '<path d="M6 12h.01M12 12h.01M18 12h.01" stroke-width="3.6"/>',
  alert:'<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5h.01"/>',
  file: '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5"/>',
  type: '<path d="M5 6.5V4.5h14v2M12 4.5v15M9 19.5h6"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
  trash:'<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/>',
  pen:  '<path d="M4 20h4L19.5 8.5l-4-4L4 16z"/>',
  spark:'<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/>'
};
function icon(name, cls = '') {
  return `<svg class="i ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ''}</svg>`;
}
/* ใส่ไอคอนให้ทุก <i data-i="ชื่อ"> */
function paintIcons(root = document) {
  root.querySelectorAll('i[data-i]').forEach(el => { el.outerHTML = icon(el.dataset.i, el.className); });
}

/* สลับสถานะในหน้าเดียวกัน: <div data-g="sum" data-s="done"> */
function setState(group, s) {
  $$(`[data-g="${group}"]`).forEach(el => { el.hidden = el.dataset.s !== s; });
  document.dispatchEvent(new CustomEvent('state', { detail: { group, s } }));
}

/* ขีดปากกาเน้นทีละอัน */
function swipe(sel, start = 200, gap = 260) {
  const els = $$(sel);
  els.forEach(e => e.classList.remove('on'));
  els.forEach((e, i) => setTimeout(() => e.classList.add('on'), calm ? 0 : start + i * gap));
}

function toast(msg) {
  $$('.toast').forEach(t => t.remove());
  const t = document.createElement('div');
  t.className = 'toast'; t.setAttribute('role', 'status'); t.textContent = msg;
  document.body.append(t); setTimeout(() => t.remove(), 2600);
}

document.addEventListener('DOMContentLoaded', () => {
  paintIcons();
  /* ลิงก์ที่ยังไม่ได้ทำในรอบนี้ */
  $$('[data-later]').forEach(a => a.addEventListener('click', e => {
    e.preventDefault(); toast('หน้านี้จะออกแบบหลังเลือกหน้าตาแล้ว');
  }));
  setTimeout(() => $('.logo .mk')?.classList.add('on'), calm ? 0 : 150);
  /* ?s=none ตอนมาจากหน้ารออัปโหลด */
  const s = new URLSearchParams(location.search).get('s');
  if (s && window.START_GROUP) setState(window.START_GROUP, s);
});
