"""Công cụ soát tay tập test, mở bằng trình duyệt trên chính máy này.

    python -m review.serve                                  # rồi mở http://127.0.0.1:8765
    python -m review.serve --port 8800 --gold C:/tmp/test.jsonl

Server chỉ nghe ở 127.0.0.1 và chỉ nhận Host là 127.0.0.1 hoặc localhost, để trang web khác không gọi
được nó. Nó đọc bản build (tập test: blocks.jsonl, docs.jsonl, ảnh cắt, ảnh trang) cùng hai file gold,
và chỉ ghi đúng một file: file quyết định (mặc định gold/test.jsonl), mỗi lần bấm chốt, loại hoặc cần
xem lại. Khung sửa tay được đổi về thang 0–1000 bằng đúng các hàm trong corpus/render.py mà build dùng.
"""
import argparse
import functools
import io
import json
import sys
import threading
import unicodedata
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image

from corpus.config import DEFAULT_CONFIG, load_config
from corpus.flags import greek_in_word_spans, is_odd_letter
from corpus.render import bbox_to_px, crop_box, pad_px, px_to_bbox
from corpus.syllables import invalid_syllables
from review.store import (DECISION_KEYS, DECISIONS_PATH, EXCLUDE_REASONS, PROPOSALS_PATH, check_bbox,
                          check_decision, clean_text, read_decisions, read_proposals, read_test_build, write_rows)
from review.textdiff import normalize, word_diff

STATIC_DIR = Path(__file__).resolve().parent / "static"
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".png": "image/png"}
BLOCK_FIELDS = ("id", "doc_key", "page_idx", "block_index", "type", "label", "label_source", "text_mineru",
                "remove_reason", "flags", "bbox", "bbox_px", "crop_box_px", "crop")
MAX_BODY = 1 << 20


def geometry(bbox, page: dict) -> dict:
    """Khung pixel và khung cắt của bbox trên trang, tính y như build."""
    width, height = page["width"], page["height"]
    px = bbox_to_px(bbox, width, height)
    box, clipped = crop_box(px, pad_px(page["dpi"]), width, height)
    return {"bbox": list(bbox), "bbox_px": list(px), "crop_box_px": list(box), "edge_clipped": clipped}


def snap_bbox(bbox, box_px, width: int, height: int) -> list[int]:
    """bbox sau khi kéo khung trên ảnh trang.

    Cạnh nào vẫn nằm đúng pixel cũ thì giữ nguyên số của bbox. Đổi bbox ra pixel rồi đổi ngược không
    trả lại đúng bbox cũ, nên nếu đổi cả bốn cạnh thì mỗi lần kéo một cạnh, ba cạnh kia sẽ nở dần ra.
    """
    old_px = bbox_to_px(bbox, width, height)
    new = px_to_bbox(box_px, width, height)
    return [b if p == q else n for b, n, p, q in zip(bbox, new, box_px, old_px)]


def letter_marks(text: str) -> dict:
    """Chỗ cần tô trên text (đã NFC): âm tiết sai, và chữ lạ hoặc chữ Hy Lạp kẹp giữa chữ Latin."""
    odd = [(i, i + 1) for i, ch in enumerate(text) if is_odd_letter(ch)]
    return {"syllables": invalid_syllables(text), "odd": sorted(odd + greek_in_word_spans(text))}


class ReviewApp:
    def __init__(self, build_dir: Path, proposals_path: Path, gold_path: Path):
        self.build_dir = Path(build_dir)
        self.docs, blocks = read_test_build(self.build_dir)
        if not all(p.get("image") for d in self.docs.values() for p in d["pages"]):
            raise SystemExit("Bản build chưa có ảnh trang của đề test: chạy python -m corpus.build --overwrite.")
        self.blocks = {b["id"]: b for b in blocks}
        self.proposals = read_proposals(proposals_path)
        unknown = sorted(set(self.proposals) - set(self.blocks))
        if unknown:
            print(f"CHÚ Ý: {len(unknown)} đề xuất không khớp block test nào, ví dụ {unknown[:3]}")
        self.gold_path = Path(gold_path)
        self.decisions = read_decisions(self.gold_path)
        self.lock = threading.Lock()

    def page(self, block: dict) -> dict:
        return self.docs[block["doc_key"]]["pages"][block["page_idx"]]

    @functools.lru_cache(maxsize=4)
    def page_image(self, doc_key: str, page_idx: int):
        with Image.open(self.build_dir / self.docs[doc_key]["pages"][page_idx]["image"]) as im:
            return im.convert("RGB")

    def state(self) -> dict:
        docs = [{"doc_key": d["doc_key"], "image_path": d["image_path"], "source_kind": d["source_kind"],
                 "pages": [{**p, "pad": pad_px(p["dpi"])} for p in d["pages"]]} for d in self.docs.values()]
        return {"gold_path": str(self.gold_path), "reasons": EXCLUDE_REASONS, "docs": docs,
                "blocks": [{k: b[k] for k in BLOCK_FIELDS} for b in self.blocks.values()],
                "proposals": self.proposals, "decisions": self.decisions}

    def check(self, body: dict) -> dict:
        block = self.blocks[body["id"]]
        text = unicodedata.normalize("NFC", body["text"])
        return {"text": text, "same": normalize(text) == normalize(block["label"]),
                "diff": word_diff(block["label"], text), **letter_marks(text)}

    def snap(self, body: dict) -> dict:
        block = self.blocks[body["id"]]
        page = self.page(block)
        bbox = check_bbox(body["bbox"])
        if body.get("box_px") is not None:
            box = body["box_px"]
            if (not isinstance(box, list) or len(box) != 4 or not all(isinstance(v, int) for v in box)
                    or not (0 <= box[0] < box[2] <= page["width"] and 0 <= box[1] < box[3] <= page["height"])):
                raise ValueError(f"box_px phải là 4 số nguyên nằm trong trang, nhận {box!r}")
            bbox = check_bbox(snap_bbox(bbox, box, page["width"], page["height"]))
        return geometry(bbox, page)

    def crop_png(self, block_id: str, bbox) -> bytes:
        block = self.blocks[block_id]
        g = geometry(check_bbox(bbox), self.page(block))
        buf = io.BytesIO()
        self.page_image(block["doc_key"], block["page_idx"]).crop(tuple(g["crop_box_px"])).save(buf, format="PNG")
        return buf.getvalue()

    def decide(self, body: dict) -> dict:
        block = self.blocks[body["id"]]
        status, label = body["status"], body.get("label")
        row = check_decision({
            "id": block["id"], "image_path": self.docs[block["doc_key"]]["image_path"],
            "blocks_hash": block["blocks_hash"], "status": status,
            "label": None if status == "excluded" or label is None else clean_text(label) or None,
            "exclude_reason": body.get("exclude_reason") if status == "excluded" else None,
            "bbox": check_bbox(body["bbox"]), "bbox_changed": list(body["bbox"]) != block["bbox"],
            "note": clean_text(body.get("note") or ""),
        })
        with self.lock:
            decisions = {**self.decisions, row["id"]: row}
            write_rows(self.gold_path, decisions, DECISION_KEYS)
            self.decisions = decisions
        return {"decision": row}


class Handler(BaseHTTPRequestHandler):
    server_version = "vi-ocr-review"

    def log_message(self, fmt, *args):
        pass  # im lặng: mỗi lần kéo khung là một yêu cầu ảnh cắt

    def _host_ok(self) -> bool:
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _send(self, status: int, body: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status: int = 200):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _file(self, base: Path, rel: str):
        base = base.resolve()
        path = (base / rel).resolve()
        content_type = CONTENT_TYPES.get(path.suffix.lower())
        if not path.is_relative_to(base) or not path.is_file() or content_type is None:
            return self._json({"error": "không có file này"}, 404)
        self._send(200, path.read_bytes(), content_type)

    def do_GET(self):
        if not self._host_ok():
            return self._json({"error": "Host không hợp lệ"}, 403)
        app = self.server.app
        url = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(url.path)
        try:
            if path == "/":
                return self._file(STATIC_DIR, "index.html")
            if path == "/api/state":
                return self._json(app.state())
            if path == "/api/crop":
                q = urllib.parse.parse_qs(url.query)
                return self._send(200, app.crop_png(q["id"][0], [int(v) for v in q["bbox"][0].split(",")]),
                                  "image/png")
            for prefix, base in (("/static/", STATIC_DIR), ("/crops/", app.build_dir / "crops"),
                                 ("/pages/", app.build_dir / "pages")):
                if path.startswith(prefix):
                    return self._file(base, path[len(prefix):])
            return self._json({"error": "không có trang này"}, 404)
        except (KeyError, IndexError, ValueError) as e:
            return self._json({"error": f"{type(e).__name__}: {e}"}, 400)

    def do_POST(self):
        if not self._host_ok():
            return self._json({"error": "Host không hợp lệ"}, 403)
        # Chỉ nhận JSON: trang web khác không gửi được JSON tới đây mà không qua bước hỏi CORS.
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self._json({"error": "chỉ nhận application/json"}, 415)
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            return self._json({"error": "yêu cầu quá lớn"}, 413)
        app = self.server.app
        route = {"/api/check": app.check, "/api/snap": app.snap, "/api/decide": app.decide}.get(self.path)
        if route is None:
            return self._json({"error": "không có API này"}, 404)
        try:
            return self._json(route(json.loads(self.rfile.read(length))))
        except (KeyError, IndexError, TypeError, ValueError) as e:
            return self._json({"error": f"{type(e).__name__}: {e}"}, 400)


def make_server(app: ReviewApp, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.app = app
    return server


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Công cụ soát tay tập test, chạy ở http://127.0.0.1:<port>/.")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="file config (mặc định vi-ocr/config.toml)")
    ap.add_argument("--version", default="v1", help="bản build (mặc định v1)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--gold", type=Path, default=DECISIONS_PATH, help="file quyết định (mặc định gold/test.jsonl)")
    ap.add_argument("--proposals", type=Path, default=PROPOSALS_PATH, help="mặc định gold/proposals.jsonl")
    a = ap.parse_args(argv)
    app = ReviewApp(load_config(a.config).data_dir / "corpus" / a.version, a.proposals, a.gold)
    server = make_server(app, a.port)
    done = sum(d["status"] != "flagged" for d in app.decisions.values())
    print(f"{len(app.blocks)} block test, {len(app.proposals)} đề xuất, {done} đã chốt hoặc loại. Ghi vào {a.gold}")
    print(f"Mở http://127.0.0.1:{a.port}/ trong trình duyệt. Ctrl+C để dừng.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
