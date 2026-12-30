"""Chữ cái và âm tiết tiếng Việt: kiểm âm tiết theo luật ghép vần, không cần từ điển.

Một âm tiết gồm âm đầu, vần và thanh. Âm tiết bị coi là sai khi vần không có trong bảng vần, khi âm
đầu sai luật chính tả (k/gh/ngh chỉ đứng trước i, y, e, ê; c/g/ng thì không), khi vần tận cùng bằng
p, t, c, ch mà không mang thanh sắc hoặc nặng, hoặc khi có hơn một dấu thanh.

Đo 21/09/2026 trên 1.852 nhãn: bắt 70 từ trong 49 block, gần như từ nào cũng là lỗi thật (HÊT, Néu,
KỸI, chêch, Phátbieu...). 42 block trong số đó chưa mang cờ nhiễu nào khác.
"""
import re
import unicodedata

TONE_MARKS = {"̀": "huyen", "́": "sac", "̉": "hoi", "̃": "nga", "̣": "nang"}
VOWELS = "aăâeêioôơuưy"
VI_LETTERS = frozenset(
    {unicodedata.normalize("NFC", v + t) for v in VOWELS + VOWELS.upper() for t in ("", *TONE_MARKS)}
    | set("đĐ")
)

RHYMES = frozenset("""
a ai ao au ay am an ang anh ap at ac ach ăm ăn ăng ăp ăt ăc âu ây âm ân âng âp ât âc
e eo em en eng ep et ec ê êu êm ên ênh êp êt êch i ia iu im in inh ip it ich y
iêu iêm iên iêng iêp iêt iêc yêu yêm yên yêt
o oi om on ong op ot oc oong ooc ô ôi ôm ôn ông ôp ôt ôc ơ ơi ơm ơn ơp ơt
u ui um un ung up ut uc ư ưa ưi ưu ưm ưn ưng ưt ưc
ua uôi uôm uôn uông uôt uôc ươi ươu ươm ươn ương ươp ươt ươc
oa oai oao oay oam oan oang oanh oap oat oac oach oăm oăn oăng oăt oăc oe oeo oen oet
uân uâng uât uây uê uêch uênh uy uya uych uynh uyt uyu uyên uyêt uơ
""".split())
# Xếp dài trước để "ngh" thắng "ng", "gi" thắng "g".
ONSETS = tuple(sorted("ngh ng nh ch gh gi kh ph th tr qu b c d đ g h k l m n p r s t v x".split(),
                      key=len, reverse=True))
FRONT_VOWELS = ("i", "y", "e", "ê")
STOP_CODAS = ("p", "t", "c", "ch")
# Từ mượn viết liền, so ở dạng chữ thường đã bỏ dấu thanh ("véctơ" thành "vectơ"). Chỉ thêm từ
# đã gặp trong corpus.
LOANWORDS = frozenset({"vectơ", "bazơ", "mômen"})

_MATH_RE = re.compile(r"\$\$.*?\$\$|\$.*?\$", re.DOTALL)


def strip_tone(word: str) -> tuple[str, list[str]]:
    """Tách dấu thanh: trả (chữ đã bỏ thanh ở dạng NFC, các thanh gặp được theo thứ tự)."""
    base, tones = [], []
    for ch in unicodedata.normalize("NFD", word):
        if ch in TONE_MARKS:
            tones.append(TONE_MARKS[ch])
        else:
            base.append(ch)
    return unicodedata.normalize("NFC", "".join(base)), tones


def is_valid_syllable(word: str) -> bool:
    base, tones = strip_tone(word.lower())
    if base in LOANWORDS:
        return True
    if len(tones) > 1:
        return False
    onset = next((o for o in ONSETS if base.startswith(o)), "")
    rhyme = base[len(onset):]
    if onset == "gi":
        # "gi" nuốt âm i của vần: gì, gìn (vần in), giếng (vần iêng).
        ok = rhyme == "" or rhyme in RHYMES or "i" + rhyme in RHYMES
    elif onset == "qu":
        ok = rhyme in RHYMES or "u" + rhyme in RHYMES
    else:
        ok = rhyme in RHYMES
    if not ok:
        return False
    front = rhyme.startswith(FRONT_VOWELS)
    if onset in ("k", "gh", "ngh") and not front:
        return False
    if onset in ("c", "g", "ng") and front:
        return False
    if base.endswith(STOP_CODAS) and (not tones or tones[0] not in ("sac", "nang")):
        return False
    return True


def _words(text: str):
    """Sinh (đầu, cuối) của từng chuỗi chữ cái trong text. Công thức $...$ bị bỏ qua."""
    blanked = _MATH_RE.sub(lambda m: " " * len(m.group()), text)
    start = None
    for i, ch in enumerate(blanked + " "):
        if unicodedata.category(ch)[0] in "LM":
            if start is None:
                start = i
        elif start is not None:
            yield start, i
            start = None


def _checkable(word: str) -> bool:
    """Chuỗi chữ chắc chắn định viết tiếng Việt: từ 2 chữ, có chữ ngoài ASCII, có nguyên âm.

    Chữ ASCII thuần (tên riêng, tiếng Anh, tên biến) không xét. Chữ có ký tự ngoài bảng chữ tiếng
    Việt (chữ Hy Lạp, chữ lạ) cũng không xét, vì cờ greek_in_word và odd_letters đã lo. Chữ không có
    nguyên âm như viết tắt ĐHQGHN hay chữ đ đứng một mình cũng bỏ qua.
    """
    if len(word) < 2 or word.isascii():
        return False
    if any(not ch.isascii() and ch not in VI_LETTERS and unicodedata.category(ch)[0] == "L" for ch in word):
        return False
    return bool(set(strip_tone(word.lower())[0]) & set(VOWELS))


def invalid_syllables(text: str) -> list[tuple[int, int]]:
    """Vị trí (đầu, cuối) của các âm tiết sai, tính trên unicodedata.normalize("NFC", text)."""
    text = unicodedata.normalize("NFC", text)
    return [(s, e) for s, e in _words(text) if _checkable(text[s:e]) and not is_valid_syllable(text[s:e])]
