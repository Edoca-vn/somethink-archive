"use strict";
// Công cụ soát tay tập test. Server: review/serve.py. Quy ước ghi nhãn: docs/labeling.md.

const $ = (sel) => document.querySelector(sel);
const REASON_TEXT = { handwriting: "chữ viết tay", unreadable: "không đọc được", not_text: "không có chữ",
                      other: "khác (cần ghi chú)" };
const STATUS_TEXT = { confirmed: "đã chốt", excluded: "đã loại", flagged: "cần xem lại", pending: "chưa làm" };

const S = {
  docs: [], docByKey: {}, blocks: [], byId: {}, index: {}, proposals: {}, decisions: {}, reasons: [],
  cur: null,        // id của block đang soát
  loaded: null,     // {text, note, bbox} lúc mở block: khác đi nghĩa là có bản sửa chưa lưu
  geom: null,       // {bbox, bbox_px, crop_box_px, edge_clipped} của khung hiện tại, do server tính
  view: "around",   // "around": quanh block, "page": cả trang
  viewRect: null,   // {x, y, s}: điểm ảnh trang (px, py) nằm ở ((px - x) * s, (py - y) * s) trên canvas
  drag: null,       // {edge, box} khi đang kéo một cạnh khung; edge 0..3 = trái, trên, phải, dưới
  guard: null,      // {target, until}: đã cảnh báo bản sửa chưa lưu cho lần chuyển block này
  checkTimer: 0, checkSeq: 0, busy: false,
};
const pageImages = new Map();

async function api(path, body) {
  const opt = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const res = await fetch(path, opt);
  const data = await res.json().catch(() => ({ error: res.statusText }));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function say(msg, kind = "") {
  const el = $("#status");
  el.textContent = msg;
  el.className = kind;
}

const statusOf = (id) => (S.decisions[id] ? S.decisions[id].status : "pending");
const sameBox = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
const pageOf = (b) => S.docByKey[b.doc_key].pages[b.page_idx];
const color = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

// ---- Nạp và chuyển block ----

async function init() {
  const st = await api("/api/state");
  S.docs = st.docs;
  S.reasons = st.reasons;
  S.proposals = st.proposals;
  S.decisions = st.decisions;
  S.blocks = st.blocks;
  for (const d of S.docs) S.docByKey[d.doc_key] = d;
  S.blocks.forEach((b, i) => { S.byId[b.id] = b; S.index[b.id] = i; });
  $("#reason").replaceChildren(...S.reasons.map((r) => {
    const o = el("option", "", REASON_TEXT[r] || r);
    o.value = r;
    return o;
  }));
  bindEvents();
  const fromHash = decodeURIComponent(location.hash.slice(1));
  await openBlock(S.byId[fromHash] ? fromHash : nextPending(null) || S.blocks[0].id);
}

function nextPending(fromId) {
  const n = S.blocks.length;
  const start = fromId == null ? 0 : S.index[fromId] + 1;
  for (let k = 0; k < n; k++) {
    const b = S.blocks[(start + k) % n];
    if (statusOf(b.id) === "pending") return b.id;
  }
  return null;
}

function initialFor(id) {
  const b = S.byId[id], d = S.decisions[id], p = S.proposals[id];
  let text = b.label;
  if (d && d.label != null) text = d.label;
  else if (p && !p.exclude) text = p.text;
  return {
    text,
    note: d ? d.note : "",
    bbox: [...(d ? d.bbox : p && p.bbox ? p.bbox : b.bbox)],
    reason: (d && d.exclude_reason) || (p && p.exclude) || S.reasons[0],
  };
}

function isDirty() {
  if (!S.loaded || !S.geom) return false;
  return $("#text").value !== S.loaded.text || $("#note").value !== S.loaded.note
    || !sameBox(S.geom.bbox, S.loaded.bbox);
}

function navigate(id) {
  if (!id || id === S.cur) return;
  if (isDirty() && !(S.guard && S.guard.target === id && Date.now() < S.guard.until)) {
    S.guard = { target: id, until: Date.now() + 5000 };
    say("Còn bản sửa chưa lưu. Bấm lần nữa để bỏ bản sửa và chuyển block.", "warn");
    return;
  }
  S.guard = null;
  openBlock(id);
}

function step(delta) {
  const b = S.blocks[S.index[S.cur] + delta];
  if (b) navigate(b.id);
}

async function openBlock(id) {
  S.cur = id;
  history.replaceState(null, "", "#" + encodeURIComponent(id));
  const start = initialFor(id);
  $("#text").value = start.text;
  $("#note").value = start.note;
  $("#reason").value = start.reason;
  S.loaded = { text: start.text, note: start.note, bbox: [...start.bbox] };
  S.geom = null;
  S.viewRect = null;
  say("");
  renderHeader();
  renderClaude();
  renderOld();
  renderSidebar();
  autoGrow();
  runCheck();
  await setBox(start.bbox, null);
}

// ---- Khung cắt ----

async function setBox(bbox, boxPx) {
  const id = S.cur;
  let g;
  try {
    g = await api("/api/snap", { id, bbox, box_px: boxPx });
  } catch (e) {
    say("Không đổi được khung: " + e.message, "error");
    if (S.geom) renderBox();
    return;
  }
  if (S.cur !== id) return;
  S.geom = g;
  renderBox();
}

function renderBox() {
  const b = S.byId[S.cur], g = S.geom;
  ["#bx0", "#by0", "#bx1", "#by1"].forEach((sel, i) => { $(sel).value = g.bbox[i]; });
  const changed = !sameBox(g.bbox, b.bbox);
  const src = changed ? `/api/crop?id=${encodeURIComponent(b.id)}&bbox=${g.bbox.join(",")}` : `/${b.crop}`;
  const img = $("#crop");
  if (img.dataset.src !== src) {
    img.dataset.src = src;
    img.src = src;
  }
  $("#boxinfo").textContent = `${changed ? "khung đã sửa" : "khung MinerU"} · bbox ${g.bbox.join(" ")}`
    + ` · px ${g.bbox_px.join(" ")}${g.edge_clipped ? " · chạm mép trang" : ""}`;
  if (!S.viewRect || !viewCovers(g.crop_box_px)) computeView();
  drawPage();
}

function fitCrop() {
  const img = $("#crop");
  if (!img.naturalWidth || !S.cur) return;
  const zoom = Math.min(4, ($("#cropwrap").clientWidth - 2) / img.naturalWidth);
  img.style.width = Math.round(img.naturalWidth * zoom) + "px";
  const b = S.byId[S.cur];
  $("#cropinfo").textContent = `ảnh cắt ${img.naturalWidth}×${img.naturalHeight} px · phóng ×${zoom.toFixed(1)}`
    + ` · ${pageOf(b).dpi} DPI · ${S.docByKey[b.doc_key].source_kind}`;
}

function loadPageImage(url) {
  let img = pageImages.get(url);
  if (!img) {
    img = new Image();
    img.onload = () => drawPage();
    img.src = url;
    pageImages.set(url, img);
  }
  return img;
}

function computeView() {
  const c = $("#page"), b = S.byId[S.cur], p = pageOf(b);
  const cw = c.clientWidth, ch = c.clientHeight;
  if (!cw || !ch) return;
  let [x0, y0, x1, y1] = [0, 0, p.width, p.height];
  if (S.view === "around" && S.geom) {
    const m = Math.round(0.05 * Math.max(p.width, p.height));
    [x0, y0, x1, y1] = S.geom.crop_box_px;
    [x0, y0, x1, y1] = [x0 - m, y0 - m, x1 + m, y1 + m];
  }
  let w = x1 - x0, h = y1 - y0;
  if (w / h < cw / ch) {
    x0 -= (h * cw / ch - w) / 2;
    w = h * cw / ch;
  } else {
    y0 -= (w * ch / cw - h) / 2;
    h = w * ch / cw;
  }
  if (S.view === "around") {  // đẩy khung nhìn vào trong trang khi được
    x0 = w >= p.width ? (p.width - w) / 2 : clamp(x0, 0, p.width - w);
    y0 = h >= p.height ? (p.height - h) / 2 : clamp(y0, 0, p.height - h);
  }
  S.viewRect = { x: x0, y: y0, s: cw / w };
}

function viewCovers(box) {
  const c = $("#page"), { x, y, s } = S.viewRect;
  return box[0] >= x && box[1] >= y && box[2] <= x + c.clientWidth / s && box[3] <= y + c.clientHeight / s;
}

function drawPage() {
  const c = $("#page"), dpr = window.devicePixelRatio || 1;
  const w = Math.round(c.clientWidth * dpr), h = Math.round(c.clientHeight * dpr);
  if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
  const ctx = c.getContext("2d");
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, w, h);
  if (!S.cur || !S.viewRect) return;
  const b = S.byId[S.cur], p = pageOf(b), { x, y, s } = S.viewRect;
  const img = loadPageImage("/" + p.image);
  if (img.complete && img.naturalWidth) {
    ctx.setTransform(dpr * s, 0, 0, dpr * s, -x * s * dpr, -y * s * dpr);
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(img, 0, 0, p.width, p.height);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const cx = (v) => (v - x) * s, cy = (v) => (v - y) * s;
  const rect = (box, stroke, width, dash) => {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.strokeRect(cx(box[0]), cy(box[1]), (box[2] - box[0]) * s, (box[3] - box[1]) * s);
  };
  ctx.font = "11px 'Segoe UI', system-ui, sans-serif";
  ctx.fillStyle = color("--other");
  for (const o of S.blocks) {  // các block khác cùng trang, theo khung MinerU
    if (o.doc_key !== b.doc_key || o.page_idx !== b.page_idx || o.id === b.id) continue;
    rect(o.bbox_px, color("--other"), 1, []);
    ctx.fillText(String(o.block_index), cx(o.bbox_px[0]) + 2, cy(o.bbox_px[1]) - 3);
  }
  if (!S.geom) return;
  const box = S.drag ? S.drag.box : S.geom.bbox_px;
  if (!S.drag) rect(S.geom.crop_box_px, color("--crop"), 1, [5, 4]);
  rect(box, color("--box"), 2, []);
  ctx.fillStyle = color("--box");
  const midX = (box[0] + box[2]) / 2, midY = (box[1] + box[3]) / 2;
  for (const [hx, hy] of [[box[0], midY], [midX, box[1]], [box[2], midY], [midX, box[3]]]) {
    ctx.fillRect(cx(hx) - 4, cy(hy) - 4, 8, 8);
  }
}

function hitEdge(ev) {
  if (!S.geom || !S.viewRect) return -1;
  const { x, y, s } = S.viewRect, [bx0, by0, bx1, by1] = S.geom.bbox_px;
  const x0 = (bx0 - x) * s, y0 = (by0 - y) * s, x1 = (bx1 - x) * s, y1 = (by1 - y) * s;
  const mx = ev.offsetX, my = ev.offsetY, tol = 7;
  const inY = my > y0 - tol && my < y1 + tol, inX = mx > x0 - tol && mx < x1 + tol;
  const hits = [[Math.abs(mx - x0), 0, inY], [Math.abs(my - y0), 1, inX], [Math.abs(mx - x1), 2, inY],
                [Math.abs(my - y1), 3, inX]].filter(([d, , ok]) => ok && d <= tol).sort((a, b) => a[0] - b[0]);
  return hits.length ? hits[0][1] : -1;
}

function bindCanvas() {
  const c = $("#page");
  c.addEventListener("pointerdown", (ev) => {
    const edge = hitEdge(ev);
    if (edge < 0) return;
    c.setPointerCapture(ev.pointerId);
    S.drag = { edge, box: [...S.geom.bbox_px] };
    ev.preventDefault();
  });
  c.addEventListener("pointermove", (ev) => {
    if (!S.drag) {
      const edge = hitEdge(ev);
      c.style.cursor = edge < 0 ? "default" : edge % 2 ? "ns-resize" : "ew-resize";
      return;
    }
    const { x, y, s } = S.viewRect, p = pageOf(S.byId[S.cur]), box = S.drag.box, edge = S.drag.edge;
    const v = Math.round(edge % 2 ? ev.offsetY / s + y : ev.offsetX / s + x);
    if (edge === 0) box[0] = clamp(v, 0, box[2] - 1);
    if (edge === 1) box[1] = clamp(v, 0, box[3] - 1);
    if (edge === 2) box[2] = clamp(v, box[0] + 1, p.width);
    if (edge === 3) box[3] = clamp(v, box[1] + 1, p.height);
    drawPage();
  });
  const finish = async (ev) => {
    if (!S.drag) return;
    const box = S.drag.box;
    S.drag = null;
    if (c.hasPointerCapture(ev.pointerId)) c.releasePointerCapture(ev.pointerId);
    if (sameBox(box, S.geom.bbox_px)) return drawPage();
    await setBox(S.geom.bbox, box);
  };
  c.addEventListener("pointerup", finish);
  c.addEventListener("pointercancel", finish);
}

// ---- Kiểm chữ ----

function scheduleCheck() {
  clearTimeout(S.checkTimer);
  S.checkTimer = setTimeout(runCheck, 300);
}

async function runCheck() {
  const id = S.cur, seq = ++S.checkSeq;
  let r;
  try {
    r = await api("/api/check", { id, text: $("#text").value });
  } catch (e) {
    say("Không kiểm được chữ: " + e.message, "error");
    return;
  }
  if (seq !== S.checkSeq || id !== S.cur) return;
  renderDiff(r);
  renderMarks(r);
  renderMath(r.text);
}

function renderDiff(r) {
  const box = $("#diff");
  if (r.same) {
    box.className = "textview quiet";
    box.textContent = "Giống nhãn cũ (không tính khác biệt về xuống dòng và dấu cách).";
    return;
  }
  box.className = "textview";
  box.replaceChildren(...r.diff.map(([kind, text]) =>
    kind === "same" ? document.createTextNode(text) : el(kind === "add" ? "ins" : "del", "", text)));
}

function renderMarks(r) {
  const box = $("#marks"), chars = Array.from(r.text);  // vị trí của server tính theo code point
  const spans = [...r.syllables.map(([s, e]) => [s, e, "syl"]), ...r.odd.map(([s, e]) => [s, e, "odd"])]
    .sort((a, b) => a[0] - b[0]);
  if (!spans.length) {
    box.className = "textview quiet";
    box.textContent = "Không thấy âm tiết sai hay chữ lạ.";
    return;
  }
  box.className = "textview";
  const parts = [];
  let pos = 0;
  for (const [s, e, cls] of spans) {
    if (s < pos) continue;
    parts.push(document.createTextNode(chars.slice(pos, s).join("")));
    const m = el("mark", cls, chars.slice(s, e).join(""));
    m.title = cls === "syl" ? "âm tiết không hợp luật ghép vần" : "chữ lạ, hoặc chữ Hy Lạp kẹp giữa chữ Latin";
    parts.push(m);
    pos = e;
  }
  parts.push(document.createTextNode(chars.slice(pos).join("")));
  box.replaceChildren(...parts);
}

function renderMath(text) {
  const box = $("#math"), has = text.includes("$");
  box.hidden = $("#mathhead").hidden = !has;
  if (!has) return;
  box.textContent = text;
  if (window.renderMathInElement) {
    window.renderMathInElement(box, {
      delimiters: [{ left: "$$", right: "$$", display: true }, { left: "$", right: "$", display: false }],
      throwOnError: false,
    });
  } else {
    box.append(el("div", "small", "Chưa tải được KaTeX từ CDN nên chưa xem trước được công thức."));
  }
}

// ---- Hiển thị ----

function renderHeader() {
  const b = S.byId[S.cur], d = S.docByKey[b.doc_key], st = statusOf(b.id), dec = S.decisions[b.id];
  $("#where").textContent = d.image_path;
  const source = b.label_source + (b.remove_reason ? ` (${b.remove_reason})` : "");
  const meta = $("#meta");
  meta.replaceChildren(`trang ${b.page_idx + 1}/${d.pages.length} · block ${b.block_index} · ${b.type} · ${source}`
    + ` · ${S.index[b.id] + 1}/${S.blocks.length}`);
  const badge = el("span", `badge st-${st}`, STATUS_TEXT[st]
    + (dec && dec.exclude_reason ? `: ${REASON_TEXT[dec.exclude_reason] || dec.exclude_reason}` : ""));
  meta.append(badge, ...b.flags.map((f) => el("span", "badge flag", f)));
}

function renderClaude() {
  const p = S.proposals[S.cur], box = $("#claude");
  box.className = "small";
  if (!p) {
    box.textContent = "Chưa có đề xuất của Claude: ô dưới đang là nhãn cũ.";
  } else if (p.exclude) {
    box.className = "small exclude";
    box.textContent = `Claude đề xuất loại: ${REASON_TEXT[p.exclude] || p.exclude}${p.note ? " · " + p.note : ""}`;
  } else {
    box.textContent = `Đề xuất của Claude${p.bbox ? " (có sửa khung)" : ""}${p.note ? " · ghi chú: " + p.note : ""}`;
  }
}

function renderOld() {
  const b = S.byId[S.cur];
  $("#oldhead").textContent = `Nhãn cũ · ${b.label_source}`;
  $("#diffhead").textContent = `So với nhãn cũ (${b.label_source})`;
  $("#oldlabel").textContent = b.label;
  $("#mineru").replaceChildren(...(b.text_mineru === b.label ? []
    : [el("h2", "", "Chữ MinerU"), el("pre", "textview", b.text_mineru)]));
}

function renderSidebar() {
  const count = (ids) => {
    const c = { confirmed: 0, excluded: 0, flagged: 0, pending: 0 };
    ids.forEach((id) => { c[statusOf(id)] += 1; });
    return c;
  };
  const all = count(S.blocks.map((b) => b.id));
  $("#total").textContent = `Xong ${all.confirmed + all.excluded}/${S.blocks.length} · chốt ${all.confirmed}`
    + ` · loại ${all.excluded} · cần xem lại ${all.flagged}`;
  const cur = S.byId[S.cur];
  $("#docs").replaceChildren(...S.docs.map((d) => {
    const blocks = S.blocks.filter((b) => b.doc_key === d.doc_key);
    const c = count(blocks.map((b) => b.id));
    const li = el("li", cur && cur.doc_key === d.doc_key ? "current" : "");
    li.append(el("div", "docname", d.image_path),
      el("div", "docstat", `${c.confirmed + c.excluded}/${blocks.length}`
        + (c.flagged ? ` · ${c.flagged} cần xem lại` : "") + ` · ${d.source_kind}`));
    const bar = el("div", "bar");
    for (const [k, v] of [["confirmed", "--ok"], ["excluded", "--gone"], ["flagged", "--warn"]]) {
      const seg = el("span");
      seg.style.width = `${(100 * c[k]) / blocks.length}%`;
      seg.style.background = `var(${v})`;
      bar.append(seg);
    }
    li.append(bar);
    if (li.className === "current") {
      const chips = el("div", "chips");
      for (const b of blocks) {
        const st = statusOf(b.id);
        const chip = el("span", `chip st-${st}${b.id === S.cur ? " current" : ""}`,
          d.pages.length > 1 ? `${b.page_idx + 1}·${b.block_index}` : String(b.block_index));
        chip.title = `trang ${b.page_idx + 1}, block ${b.block_index}: ${STATUS_TEXT[st]}`;
        chip.addEventListener("click", (ev) => { ev.stopPropagation(); navigate(b.id); });
        chips.append(chip);
      }
      li.append(chips);
    }
    li.addEventListener("click", () => {
      const pending = blocks.find((b) => statusOf(b.id) === "pending");
      navigate((pending || blocks[0]).id);
    });
    return li;
  }));
}

function autoGrow() {
  const t = $("#text");
  t.style.height = "auto";
  t.style.height = Math.max(90, t.scrollHeight + 2) + "px";
}

// ---- Quyết định ----

async function decide(status) {
  if (S.busy || !S.geom) return;
  const id = S.cur;
  S.busy = true;
  try {
    const r = await api("/api/decide", {
      id, status, label: $("#text").value, bbox: S.geom.bbox, note: $("#note").value,
      exclude_reason: status === "excluded" ? $("#reason").value : null,
    });
    S.decisions[id] = r.decision;
    S.loaded = { text: $("#text").value, note: $("#note").value, bbox: [...S.geom.bbox] };
    const msg = `Đã lưu ${id}: ${STATUS_TEXT[status]}.`;
    const next = nextPending(id);
    if (next && next !== id) {
      await openBlock(next);
      say(`${msg} Đang ở block chưa làm kế tiếp.`, "ok");
    } else {
      renderHeader();
      renderSidebar();
      say(`${msg}${next ? "" : " Không còn block nào chưa làm."}`, "ok");
    }
  } catch (e) {
    say("Không lưu được: " + e.message, "error");
  } finally {
    S.busy = false;
  }
}

function bindEvents() {
  $("#text").addEventListener("input", () => { autoGrow(); scheduleCheck(); });
  $("#crop").addEventListener("load", fitCrop);
  $("#confirm").addEventListener("click", () => decide("confirmed"));
  $("#flag").addEventListener("click", () => decide("flagged"));
  $("#exclude").addEventListener("click", () => decide("excluded"));
  $("#to-proposal").addEventListener("click", () => {
    const b = S.byId[S.cur], p = S.proposals[S.cur];
    $("#text").value = p && !p.exclude ? p.text : b.label;
    if (p && p.exclude) $("#reason").value = p.exclude;
    autoGrow();
    runCheck();
    setBox(p && p.bbox ? p.bbox : b.bbox, null);
  });
  $("#to-old").addEventListener("click", () => {
    $("#text").value = S.byId[S.cur].label;
    autoGrow();
    runCheck();
  });
  $("#prev").addEventListener("click", () => step(-1));
  $("#next").addEventListener("click", () => step(1));
  $("#next-pending").addEventListener("click", () => {
    const next = nextPending(S.cur);
    if (next && next !== S.cur) navigate(next);
    else say("Không còn block nào chưa làm.", "ok");
  });
  $("#view").addEventListener("click", () => {
    S.view = S.view === "around" ? "page" : "around";
    $("#view").textContent = S.view === "around" ? "Cả trang" : "Quanh block";
    computeView();
    drawPage();
  });
  $("#reset-box").addEventListener("click", () => setBox(S.byId[S.cur].bbox, null));
  for (const sel of ["#bx0", "#by0", "#bx1", "#by1"]) {
    $(sel).addEventListener("change", () => {
      setBox(["#bx0", "#by0", "#bx1", "#by1"].map((s) => Number($(s).value)), null);
    });
  }
  bindCanvas();
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      decide("confirmed");
    } else if (e.altKey && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
      e.preventDefault();
      step(e.key === "ArrowLeft" ? -1 : 1);
    }
  });
  window.addEventListener("beforeunload", (e) => {
    if (isDirty()) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
  window.addEventListener("resize", () => {
    if (!S.cur) return;
    computeView();
    drawPage();
    fitCrop();
  });
}

init().catch((e) => say("Không nạp được dữ liệu: " + e.message, "error"));
