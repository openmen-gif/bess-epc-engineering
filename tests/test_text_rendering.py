"""화면 글자 깨짐 회귀 시험.

1) 굵게(**) 기호 노출 — CommonMark 는 닫는 `**` 바로 앞이 문장부호이고 바로 뒤가
   글자(한글 조사 등)면 닫는 기호로 보지 않는다. `**85% (41.1 kW)**를` 이 화면에
   기호째로 찍힌 원인이다(2026-11-30). pages/·utils/ 의 문자열 리터럴을 전수 검사한다.
2) 지표 카드 값 말줄임 — 값 글자 크기를 2rem 으로 고정하면 좁은 카드에서
   `1,33…` 처럼 잘린다. 카드 폭 기준 크기와 줄바꿈 허용이 유지되는지 본다.
"""
import ast
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN_DIRS = ("pages", "utils")
ENTRY_FILES = ("Dashboard.py",)
_DELIM = re.compile(r"(?<!\*)\*\*(?!\*)")


def _is_punct(ch: str) -> bool:
    return unicodedata.category(ch)[0] in "PS"


def broken_bold(text: str) -> list[str]:
    """열리거나 닫히지 못해 화면에 `**` 로 남는 구분자 주변 글자를 돌려준다."""
    hits = []
    for line in text.split("\n"):
        delims = list(_DELIM.finditer(line))
        # 홀수 개면 `"**" + 이름 + "**"` 같은 덧셈 조각이라 이 줄만으로 판정할 수 없다
        if len(delims) < 2 or len(delims) % 2:
            continue
        opened = False
        for m in delims:
            before = line[m.start() - 1] if m.start() > 0 else " "
            after = line[m.end()] if m.end() < len(line) else " "
            b_ws, a_ws = before.isspace(), after.isspace()
            can_open = (not a_ws) and (not _is_punct(after) or b_ws or _is_punct(before))
            can_close = (not b_ws) and (not _is_punct(before) or a_ws or _is_punct(after))
            if (can_close if opened else can_open):
                opened = not opened
            else:
                hits.append(line[max(0, m.start() - 20):m.end() + 10])
    return hits


def _string_literals(tree: ast.AST):
    """(줄 번호, 글자) — f-string 은 끼워 넣는 값을 숫자 1 로 바꿔 한 덩어리로 본다."""
    inside_fstring = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            parts = []
            for value in node.values:
                inside_fstring.add(id(value))
                is_text = isinstance(value, ast.Constant) and isinstance(value.value, str)
                parts.append(value.value if is_text else "1")
            yield node.lineno, "".join(parts)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in inside_fstring):
            yield node.lineno, node.value


def _source_files():
    for name in ENTRY_FILES:
        yield ROOT / name
    for folder in SCAN_DIRS:
        yield from sorted((ROOT / folder).rglob("*.py"))


def test_detector_flags_the_reported_sentence():
    # 음성·양성 대조 쌍 — 검출기가 실제 증상을 잡고, 고친 문장은 통과시킨다
    assert broken_bold("셀 발열의 **85% (41.1 kW)**를 즉시 배출") != []
    assert broken_bold("셀 발열의 **85%** (41.1 kW)를 즉시 배출") == []
    assert broken_bold("편차가 **ΔT 2.5 °C**로 제어됩니다.") == []
    assert broken_bold("**허용전류 (선정 단면적의 공인 테이블 값)**") == []


def test_no_bold_marker_leaks_in_ui_strings():
    found = []
    for path in _source_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for lineno, text in _string_literals(tree):
            for hit in broken_bold(text):
                found.append(f"{path.relative_to(ROOT).as_posix()}:{lineno}: {hit!r}")
    assert not found, "굵게 기호(**)가 화면에 그대로 보입니다:\n" + "\n".join(found)


def test_metric_value_is_not_truncated_by_css():
    css = (ROOT / "utils" / "css_loader.py").read_text(encoding="utf-8")
    base = css.split("@media (max-width: 768px)")[0]
    value_rule = base.split('[data-testid="stMetricValue"] {')[1].split("}")[0]
    assert "container-type: inline-size" in base
    assert "cqi" in value_rule, "값 글자 크기는 카드 폭 기준이어야 합니다"
    assert "font-size: 2.0rem" not in value_rule
    wrap_rule = base.split('[data-testid="stMetricValue"] > div {')[1].split("}")[0]
    assert "white-space: normal" in wrap_rule and "text-overflow: clip" in wrap_rule


def test_tab_labels_stay_on_one_line_at_every_width():
    css = (ROOT / "utils" / "css_loader.py").read_text(encoding="utf-8")
    base = css.split("@media (max-width: 768px)")[0]
    assert '.stApp .stTabs [data-baseweb="tab-list"] button *' in base
    tab_rule = base.split('.stApp .stTabs [data-baseweb="tab-list"] button * {')[1].split("}")[0]
    assert "white-space: nowrap" in tab_rule
