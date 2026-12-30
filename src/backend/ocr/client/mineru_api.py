"""
Client gọi mineru.net Precision API (bản VLM) theo luồng BATCH-UPLOAD cho FILE LOCAL — không cần host
file public:
  1) POST /api/v4/file-urls/batch          → nhận batch_id + presigned PUT urls
  2) PUT bytes từng file lên url tương ứng (KHÔNG kèm Authorization)
  3) GET  /api/v4/extract-results/batch/{batch_id} (poll) → state; 'done' → full_zip_url
  4) tải ZIP kết quả (full.md + *_content_list.json ...)
Chỉ gọi HTTP (httpx) — không đụng model/torch. Doc: https://mineru.net/apiManage/docs
"""
from __future__ import annotations

import asyncio
import time
from typing import Callable, Optional

import httpx

from .models import FileResult


class MineruError(RuntimeError):
    pass


def _unwrap(payload: dict) -> dict:
    """Kiểm tra code==0 (ok) rồi trả data; ngược lại ném lỗi kèm msg."""
    code = payload.get("code")
    if code not in (0, "0"):
        raise MineruError(f"MinerU API trả code={code}: {payload.get('msg')}")
    return payload.get("data") or {}


class MineruClient:
    def __init__(
        self,
        token: str,
        base_url: str = "https://mineru.net",
        *,
        model_version: str = "vlm",
        is_ocr: bool = True,
        enable_formula: bool = True,
        enable_table: bool = True,
        language: str = "",
        poll_timeout: float = 900,
        poll_interval: float = 5,
    ) -> None:
        if not token:
            raise MineruError("Thiếu MINERU_API_TOKEN — lấy token ở https://mineru.net/apiManage")
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.model_version = model_version
        self.is_ocr = is_ocr
        self.enable_formula = enable_formula
        self.enable_table = enable_table
        self.language = language
        self.poll_timeout = poll_timeout
        self.poll_interval = poll_interval

    @property
    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}

    async def _request_upload_urls(self, client: httpx.AsyncClient, files_meta: list[dict]):
        body: dict = {
            "files": files_meta,
            "model_version": self.model_version,
            "is_ocr": self.is_ocr,
            "enable_formula": self.enable_formula,
            "enable_table": self.enable_table,
        }
        if self.language:
            body["language"] = self.language
        r = await client.post(
            f"{self.base_url}/api/v4/file-urls/batch", json=body, headers=self._headers
        )
        r.raise_for_status()
        data = _unwrap(r.json())
        return data["batch_id"], data["file_urls"]

    async def submit_files(
        self, client: httpx.AsyncClient, files: list[tuple[str, bytes, str]]
    ) -> str:
        """files: list[(name, bytes, data_id)]. Trả batch_id sau khi PUT xong tất cả."""
        files_meta = [{"name": name, "data_id": data_id} for name, _b, data_id in files]
        batch_id, urls = await self._request_upload_urls(client, files_meta)
        if len(urls) != len(files):
            raise MineruError(f"Số URL upload ({len(urls)}) != số file ({len(files)})")
        for (name, blob, _did), url in zip(files, urls):
            # Presigned OSS URL: PUT thẳng bytes, KHÔNG kèm Authorization header.
            resp = await client.put(url, content=blob)
            resp.raise_for_status()
        return batch_id

    async def poll_batch(
        self,
        client: httpx.AsyncClient,
        batch_id: str,
        on_progress: Optional[Callable[[list[FileResult]], None]] = None,
    ) -> list[FileResult]:
        """Poll tới khi mọi file done/failed hoặc hết timeout. Trả list[FileResult]."""
        deadline = time.monotonic() + self.poll_timeout
        while True:
            r = await client.get(
                f"{self.base_url}/api/v4/extract-results/batch/{batch_id}", headers=self._headers
            )
            r.raise_for_status()
            data = _unwrap(r.json())
            results = [FileResult.model_validate(x) for x in data.get("extract_result", [])]
            if on_progress:
                on_progress(results)
            if results and all(fr.state in ("done", "failed") for fr in results):
                return results
            if time.monotonic() > deadline:
                raise MineruError(f"Quá thời gian chờ ({self.poll_timeout:.0f}s) cho batch {batch_id}")
            await asyncio.sleep(self.poll_interval)

    async def download_zip(self, client: httpx.AsyncClient, url: str) -> bytes:
        r = await client.get(url)
        r.raise_for_status()
        return r.content

    async def run_batch(
        self,
        files: list[tuple[str, bytes, str]],
        on_progress: Optional[Callable[[list[FileResult]], None]] = None,
    ) -> list[tuple[FileResult, Optional[bytes]]]:
        """Toàn luồng cho nhiều file: submit → poll → tải ZIP. Trả list[(FileResult, zip_bytes|None)]."""
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
            batch_id = await self.submit_files(client, files)
            results = await self.poll_batch(client, batch_id, on_progress)
            out: list[tuple[FileResult, Optional[bytes]]] = []
            for fr in results:
                blob = None
                if fr.state == "done" and fr.full_zip_url:
                    blob = await self.download_zip(client, fr.full_zip_url)
                out.append((fr, blob))
            return out
