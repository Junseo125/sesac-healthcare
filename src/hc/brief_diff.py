"""Day18 브리핑 비교기 — 원본(검증된) 초안과 샘플 초안을 줄마다 대조해 다른 점을 찾고,
원본과 숫자·의미가 100% 같은 '고친 샘플'을 변경 주석과 함께 만든다.

쓰는 법:  uv run python -m hc.brief_diff 원본.md 샘플.md [-o 고친샘플.md]
종료 코드: 0 = 다른 점 없음 · 1 = 변경 있음 · 2 = 사용법 오류

판정 기준(한 줄씩, 근거 ID가 가장 많이 겹치는 원본 줄과 짝지음)
- 숫자: 단위(명·%·배)가 붙은 숫자를 쉼표·부호를 떼고 비교 → 다르면 원본 문장으로 교체
- 근거 ID: [E..] 꼬리표가 다르면 원본 문장으로 교체
- 의미: 대상(인플루엔자/입원환자/RSV)·비교 기준(전주/전년 같은 주/유행기준)이 원본과 어긋나거나,
        방향(증가/감소)이 원본과 다르면 원본 문장으로 교체
- 금지 표현: 표현만 고쳐서 문장을 살릴 수 있으면 고치고, 아니면 원본 문장으로 교체
- 숫자·의미가 같고 말투만 다른 줄은 샘플 그대로 두고 '표현 차이'로만 보고
- 원본에만 있는 줄은 넣고, 샘플에만 있는 줄은 뺀다. 제목·출처 줄은 원본과 같아야 한다.
고친 줄 아래에는 <!-- 변경 N · 종류: 내용 | 전: 샘플 원문 --> 주석을 단다(화면에는 안 보이고 파일에 남음).
"""
import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from hc.brief_check import BANNED as CHECK_BANNED
from hc.brief_check import CONSTANTS, NUM, TAG, norm

BANNED = CHECK_BANNED + ["원인"]          # 검증기 목록 + 지시문 규칙 4의 '원인'

# 금지 표현 고치기(정규식, 바꿀 말, 설명) — 위에서부터 차례로 적용
REWRITES = [
    (re.compile(r"(증가|감소)해\s*(?:사상 최대|역대\s*최[고대]|처음으로\s*\S+)\s*수준(?:입니다|이다)"),
     r"\1했습니다", "근거 없는 최상급 해석 삭제"),
    (re.compile(r"(?:확실히|반드시)\s*"), "", "단정 부사 삭제"),
]

# 의미를 정하는 낱말 → 같은 뜻끼리 하나의 이름으로
MEANING = {
    "대상": {"인플루엔자": "인플루엔자", "의사환자 분율": "인플루엔자",
             "급성호흡기감염증": "입원환자", "입원환자": "입원환자", "RSV": "RSV"},
    "비교 기준": {"전주": "전주", "지난주": "전주", "전년 같은 주": "전년", "전년 동기": "전년",
                  "유행기준": "유행기준"},
    "방향": {"증가": "증가", "늘었": "증가", "감소": "감소", "줄었": "감소"},
}
LINE_TAG = re.compile(r"^(.*?)\s*(\[[E0-9·]+\])\s*$")   # 문장 | 줄 끝 꼬리표


@dataclass
class Change:
    no: int          # 변경 번호(1부터)
    kind: str        # 교체 · 수정 · 추가 · 삭제
    line: int        # 샘플 파일의 줄 번호(추가는 0)
    before: str
    after: str
    detail: str


def nums(text: str) -> list:
    """단위가 붙은 숫자(단위 상수 제외)를 정규화해 정렬한 목록"""
    return sorted(norm(n) for n, _ in NUM.findall(text) if n not in CONSTANTS)


def terms(text: str) -> dict:
    """{'대상': {...}, '비교 기준': {...}, '방향': {...}}"""
    return {g: {c for w, c in m.items() if w in text} for g, m in MEANING.items()}


def banned_in(text: str) -> list:
    return [w for w in BANNED if w in text]


def differences(orig: str, samp: str) -> list:
    """숫자·근거 ID·의미가 원본과 다른 점(빈 목록 = 같음). 말투 차이는 세지 않는다."""
    out = []
    on, sn = nums(orig), nums(samp)
    if on != sn:
        miss = [n for n in on if n not in sn]
        extra = [n for n in sn if n not in on]
        out.append(f"숫자 — 샘플에만 {extra or '없음'}, 원본에만 {miss or '없음'}")
    ot, st = TAG.findall(orig), TAG.findall(samp)
    if ot != st:
        out.append(f"근거 ID — {'·'.join(st) or '없음'} → {'·'.join(ot)}")
    om, sm = terms(orig), terms(samp)
    if om["방향"] != sm["방향"]:
        out.append(f"방향 — {'/'.join(sorted(sm['방향'])) or '없음'} → {'/'.join(sorted(om['방향']))}")
    for g in ("대상", "비교 기준"):
        if not sm[g] <= om[g]:                     # 샘플이 원본에 없는 대상·기준을 말함 = 뜻이 바뀜
            out.append(f"{g} — 샘플 {sorted(sm[g])} ≠ 원본 {sorted(om[g])}")
    return out


def formal(line: str, like: str) -> str:
    """원본 문장('~했다.')을 샘플 말투('~했습니다', 마침표 없음)에 맞춘다. 숫자·낱말은 그대로."""
    m, s = LINE_TAG.match(line), LINE_TAG.match(like)
    if not (m and s) or not re.search(r"(습니다|입니다)\.?$", s.group(1)):
        return line
    body = m.group(1).rstrip()
    body = re.sub(r"했다\.?$", "했습니다", body)
    body = re.sub(r"이다\.?$", "입니다", body)
    if not s.group(1).endswith("."):
        body = body.rstrip(".")
    return f"{body} {m.group(2)}"


def rewrite_banned(samp: str) -> tuple:
    """금지 표현을 규칙으로 고친다 → (고친 줄, 설명 목록)"""
    notes = []
    for pat, rep, why in REWRITES:
        new = pat.sub(rep, samp)
        if new != samp:
            notes.append(why)
            samp = new
    return samp, notes


def align(orig: list, samp: list) -> dict:
    """샘플 줄 번호 → 원본 줄 번호. 근거 ID가 가장 많이 겹치는 원본 줄과 짝, 꼬리표가 없으면 같은 순서."""
    pairs, used = {}, set()
    for si, s in enumerate(samp):
        st = set(TAG.findall(s))
        best, score = None, 0.0
        for oi, o in enumerate(orig):
            ot = set(TAG.findall(o))
            if oi in used or not (st | ot):
                continue
            j = len(st & ot) / len(st | ot)
            if j > score:
                best, score = oi, j
        if best is None and not st and nums(s) and si < len(orig) and si not in used:
            best = si                              # 꼬리표만 빠진 숫자 문장 → 같은 순서의 원본과 짝
        # 꼬리표도 숫자도 없는 문장은 근거 없는 해석 → 짝 없음(삭제 대상)
        if best is not None:
            pairs[si] = best
            used.add(best)
    return pairs


def comment(c: Change) -> str:
    text = f"변경 {c.no} · {c.kind}: {c.detail}" + (f" | 전: {c.before}" if c.before else "")
    return f"<!-- {text.replace('--', '- -')} -->"


def compare(orig_text: str, samp_text: str) -> tuple:
    """→ (고친 샘플 문서, 변경 목록, 표현 차이 목록)"""
    o_lines, s_lines = orig_text.splitlines(), samp_text.splitlines()
    o_bul = [l for l in o_lines if l.startswith("- ")]
    s_idx = [i for i, l in enumerate(s_lines) if l.startswith("- ")]   # 샘플 파일에서의 위치
    s_bul = [s_lines[i] for i in s_idx]
    changes, notes = [], []

    def add(kind, line, before, after, detail):
        c = Change(len(changes) + 1, kind, line, before, after, detail)
        changes.append(c)
        return c

    def head_or_tail(pred, label):
        """제목·출처 줄: 원본과 글자까지 같아야 한다"""
        o = next((l for l in o_lines if pred(l)), "")
        si = next((i for i, l in enumerate(s_lines) if pred(l)), None)
        s = s_lines[si] if si is not None else ""
        if s == o:
            return [o]
        c = add("교체" if s else "추가", si + 1 if si is not None else 0, s, o, f"{label}을 원본과 같게")
        return [o, comment(c)]

    out = head_or_tail(lambda l: l.startswith("# "), "제목") + [""]

    pairs = align(o_bul, s_bul)
    by_orig = {oi: si for si, oi in pairs.items()}
    for si, s in enumerate(s_bul):                          # 원본과 짝이 없는 샘플 줄 → 삭제
        if si not in pairs:
            add("삭제", s_idx[si] + 1, s, "", "원본에 없는 문장" + (f", 금지 표현 {banned_in(s)}" if banned_in(s) else ""))
    for oi, o in enumerate(o_bul):                          # 원본 순서대로 만든다
        if oi not in by_orig:
            c = add("추가", 0, "", o, "샘플에 빠진 원본 문장")
            out += [o, comment(c)]
            continue
        si = by_orig[oi]
        s, ln = s_bul[si], s_idx[si] + 1
        diff, bad = differences(o, s), banned_in(s)
        if not diff and not bad:
            if s != o:
                notes.append(f"{ln}줄: 표현 차이(숫자·의미 동일) — 샘플 유지")
            out.append(s)
            continue
        if not diff:                                        # 숫자·의미는 맞고 금지 표현만 있음 → 표현만 고침
            new, why = rewrite_banned(s)
            if not banned_in(new) and not differences(o, new):
                c = add("수정", ln, s, new, f"금지 표현 {bad} → {'·'.join(why)}")
                out += [new, comment(c)]
                continue
            diff = [f"금지 표현 {bad}을 규칙으로 고칠 수 없음"]
        elif bad:
            diff.append(f"금지 표현 {bad}")
        new = formal(o, s)
        c = add("교체", ln, s, new, "원본 문장으로 — " + " / ".join(diff))
        out += [new, comment(c)]

    out += [""] + head_or_tail(lambda l: l.startswith("출처:"), "출처 줄")
    if out and orig_text.endswith("\n"):
        out.append("")
    return "\n".join(out), changes, notes


def report(changes: list, notes: list) -> str:
    rows = [f"변경 {c.no} [{c.kind}] " + (f"{c.line}줄" if c.line else "새 줄") + f" — {c.detail}"
            + (f"\n    전: {c.before}" if c.before else "") + (f"\n    후: {c.after}" if c.after else "")
            for c in changes]
    rows += [f"참고 {n}" for n in notes]
    rows.append(f"변경 {len(changes)}건" if changes else "다른 점 없음 — 원본과 숫자·의미가 같음")
    return "\n".join(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="원본·샘플 브리핑 비교 후 고친 샘플 만들기")
    ap.add_argument("original")
    ap.add_argument("sample")
    ap.add_argument("-o", "--out", help="고친 샘플을 저장할 파일(없으면 화면에 출력)")
    a = ap.parse_args(argv)
    fixed, changes, notes = compare(Path(a.original).read_text(encoding="utf-8"),
                                    Path(a.sample).read_text(encoding="utf-8"))
    print(report(changes, notes))
    if a.out:
        Path(a.out).write_text(fixed, encoding="utf-8")
        print(f"저장: {a.out}")
    else:
        print("\n----- 고친 샘플 -----\n" + fixed)
    return 1 if changes else 0


if __name__ == "__main__":
    sys.exit(main())
