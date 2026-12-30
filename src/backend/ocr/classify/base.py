"""
CHỖ CẮM cho bài toán phân loại chữ IN vs chữ VIẾT TAY (model bàn sau).

Ý tưởng: mỗi block MinerU có `bbox` → pipeline crop ảnh gốc theo bbox → hỏi classifier → block 'hand'
(nháp của sinh viên) bị loại khỏi markdown nạp RAG. Bài toán tổng quát (không phụ thuộc màu mực).

Hiện chỉ có `PassthroughClassifier` (coi mọi block là 'print' → giữ hết) để pipeline chạy end-to-end
mà chưa cần model nặng (torch/onnx). Khi làm thật: thêm impl mới trong classify/ cài `Classifier`,
và bật nhánh lọc trong pipeline.apply_classifier.
"""
from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

Label = Literal["print", "hand"]


@runtime_checkable
class Classifier(Protocol):
    def classify(self, image_crop) -> Label:  # noqa: ANN001  (PIL.Image — tránh phụ thuộc cứng)
        """Nhận 1 ảnh crop của block, trả 'print' hoặc 'hand'."""
        ...


class PassthroughClassifier:
    """Giữ mọi block (luôn 'print'). Mặc định khi chưa có model thật."""

    def classify(self, image_crop) -> Label:  # noqa: ANN001
        return "print"
