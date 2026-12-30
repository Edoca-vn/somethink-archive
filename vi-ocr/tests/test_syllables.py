import unicodedata

from corpus.syllables import invalid_syllables, is_valid_syllable, strip_tone

# Chữ thường gặp trong đề: đủ 6 thanh, gi/qu, k/gh/ngh, vần ba âm, từ mượn.
EXAM_WORDS = """
Đại học Quốc gia Hà Nội Trường Khoa Toán Cơ Tin học ĐỀ THI CUỐI KỲ HỌC KỲ năm học môn Giải tích
Đại số tuyến tính Xác suất thống kê Phương trình vi phân Tối ưu hóa hoá Mật mã và an toàn dữ liệu
Thời gian làm bài phút không kể thời gian phát đề Câu điểm Cho hàm số Tính tích phân Chứng minh rằng
với mọi Tìm nghiệm tổng quát của hệ ma trận định thức hạng véctơ vectơ riêng giá trị chéo không gian
cơ sở chiều biến ngẫu nhiên kỳ vọng phương sai độ lệch chuẩn khoảng tin cậy giả thuyết kiểm mẫu trung
bình đạo hàm cực trị điều kiện hội tụ chuỗi lũy thừa miền đường cong mặt loại được sử dụng tài liệu
Sinh viên Ghi chú Cán bộ coi thi giải thích gì thêm xấp xỉ lặp sai số khóa khối chữ ký ràng buộc mục
tiêu đối ngẫu lồi khiển quỹ đạo ngoài nhận xét đúng dãy giới hạn liên tục khả vi đều tuyệt tương
đương nếu thì và hoặc là có một hai ba bốn sáu bảy tám chín mười giữa quyết giếng gìn quả quy người
nghĩa ghi kết hết hệt hóc thuở khuya khuỷu boong xoong ngoằn Nguyễn Huỳnh bazơ mômen
"""

# Lỗi thật đo được trong corpus ngày 21/09/2026.
CORPUS_ERRORS = ("HÊT Hêt Néu vécto NIHÊN HỒA KỸI chêch CRỦ Chínhtau HIỆI KÝI MÔNỊ SCHÍA Uóc VIÊT Xáe "
                 "Yèu bién chuán chéa chỉi hòu kàn métt phaút suát sìng thêng tée đấtm Phátbieu").split()


def test_exam_words_are_valid():
    for word in EXAM_WORDS.split():
        assert is_valid_syllable(word), word
    assert invalid_syllables(EXAM_WORDS) == []


def test_corpus_errors_are_caught():
    for word in CORPUS_ERRORS:
        assert not is_valid_syllable(word), word
    text = " ".join(CORPUS_ERRORS)
    assert [text[s:e] for s, e in invalid_syllables(text)] == CORPUS_ERRORS


def test_spelling_rules_for_k_gh_ngh():
    for word in ("kí", "kể", "ghế", "nghĩ", "nghiệm", "cá", "gà", "ngà", "gì", "giếng"):
        assert is_valid_syllable(word), word
    for word in ("kà", "ghà", "nghá", "cí", "gé", "ngé"):
        assert not is_valid_syllable(word), word


def test_stop_codas_take_only_sac_or_nang():
    for word in ("hết", "hệt", "hóc", "họp", "hách", "hạch"):
        assert is_valid_syllable(word), word
    for word in ("hêt", "hềt", "hểt", "hễt", "hòc", "hàch"):
        assert not is_valid_syllable(word), word


def test_at_most_one_tone_mark():
    assert strip_tone("hóà") == ("hoa", ["sac", "huyen"])
    assert not is_valid_syllable("hóà")


def test_skipped_words():
    # ASCII thuần, một chữ, không có nguyên âm, trong công thức, có chữ Hy Lạp hoặc chữ lạ.
    for text in ("Tinh toan matrix", "đ", "ĐHQGHN TP.HCM", "$Néu$ và $$\nHÊT\n$$", "tαp dειn", "cūng"):
        assert invalid_syllables(text) == [], text


def test_spans_are_on_nfc_text():
    text = "Néu $x$ thì HÊT."
    assert invalid_syllables(text) == [(0, 3), (12, 15)]
    assert invalid_syllables(unicodedata.normalize("NFD", text)) == [(0, 3), (12, 15)]
