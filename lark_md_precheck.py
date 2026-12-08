#!/usr/bin/env python
"""飞书 Markdown 导入预检：转义代码区之外的敏感字符；统计并对比文档结构数量。

用法：
  python -X utf8 lark_md_precheck.py escape <in.md> [-o out.md]   # 转义后另存，默认 <in>.escaped.md
  python -X utf8 lark_md_precheck.py stats  <a.md> [<b.md>]       # 标题/表格行/围栏/链接数；两个文件则并排对比

踩坑（导入实测）：
  - 代码围栏、行内代码之外的 $ < _ ~ [ ] 会被飞书当成公式 / HTML / 斜体 / 删除线 / 链接，静默丢字
  - 中文区间写法 "1~2 周" 的 ~ 同样要转义
  - 加粗 **...** 要先识别成整体再处理内部文本（递归分词），否则转义会把 ** 对切开
  - 链接 [text](url) 只转义 text，绝不能在 url 后面补 ](
  - 导入后用 stats 对账：标题数、表格行数、围栏数、链接数与源文件不一致，就是导入丢了内容
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

ESCAPES = {"$": "\\$", "<": "&lt;", "_": "\\_", "~": "\\~", "[": "\\[", "]": "\\]"}
LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
FENCE_PREFIXES = ("```", "~~~")


def escape_text(text: str) -> str:
    """转义纯文本；已带反斜杠的字符不重复转义。"""
    out: list[str] = []
    for i, ch in enumerate(text):
        if ch in ESCAPES and (i == 0 or text[i - 1] != "\\"):
            out.append(ESCAPES[ch])
        else:
            out.append(ch)
    return "".join(out)


def escape_bold(segment: str) -> str:
    """加粗内部递归处理：保留 ** 标记，只处理夹在中间的文本。"""
    if "**" not in segment:
        return escape_text(segment)
    parts: list[str] = []
    pos = 0
    for m in BOLD_RE.finditer(segment):
        parts.append(escape_text(segment[pos : m.start()]))
        parts.append(f"**{escape_inline(m.group(1))}**")
        pos = m.end()
    parts.append(escape_text(segment[pos:]))
    return "".join(parts)


def escape_inline(segment: str) -> str:
    """处理一行中代码区间之外的部分：先保护链接 URL，再递归处理加粗，剩余文本转义。"""
    out: list[str] = []
    pos = 0
    for m in LINK_RE.finditer(segment):
        out.append(escape_bold(segment[pos : m.start()]))
        out.append(f"[{escape_bold(m.group(1))}]({m.group(2)})")
        pos = m.end()
    out.append(escape_bold(segment[pos:]))
    return "".join(out)


def escape_line(line: str) -> str:
    """按反引号切分：奇数段是行内代码，原样保留。"""
    parts = line.split("`")
    return "`".join(part if i % 2 else escape_inline(part) for i, part in enumerate(parts))


def escape_markdown(md: str) -> str:
    lines: list[str] = []
    in_fence = False
    for line in md.splitlines(keepends=True):
        if line.lstrip().startswith(FENCE_PREFIXES):
            in_fence = not in_fence
            lines.append(line)
            continue
        lines.append(line if in_fence else escape_line(line))
    return "".join(lines)


def stats(md: str) -> dict[str, int]:
    counts = {"headings": 0, "table_rows": 0, "fences": 0, "links": 0}
    in_fence = False
    for line in md.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(FENCE_PREFIXES):
            in_fence = not in_fence
            counts["fences"] += 1
            continue
        if in_fence:
            continue
        if re.match(r"#{1,6}\s", stripped):
            counts["headings"] += 1
        if stripped.startswith("|") and stripped.rstrip().endswith("|"):
            counts["table_rows"] += 1
        counts["links"] += len(LINK_RE.findall(stripped))
    counts["fences"] //= 2
    return counts


def print_stats(a: Path, a_stats: dict[str, int], b: Path | None, b_stats: dict[str, int] | None) -> None:
    header = f"{'结构':12s}{a.name:>24s}"
    if b:
        header += f"{b.name:>24s}{'差异':>8s}"
    print(header)
    for key in a_stats:
        row = f"{key:12s}{a_stats[key]:>24d}"
        if b:
            diff = b_stats[key] - a_stats[key]
            row += f"{b_stats[key]:>24d}{('' if diff == 0 else f'{diff:+d}'):>8s}"
        print(row)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("escape")
    p.add_argument("src", type=Path)
    p.add_argument("-o", "--out", type=Path, help="默认 <src>.escaped.md")
    p = sub.add_parser("stats")
    p.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args(argv)

    if args.cmd == "escape":
        out = args.out or args.src.with_suffix(".escaped.md")
        out.write_text(escape_markdown(args.src.read_text(encoding="utf-8")), encoding="utf-8")
        print(out)
    elif len(args.files) == 1:
        a = args.files[0]
        print_stats(a, stats(a.read_text(encoding="utf-8")), None, None)
    else:
        a, b = args.files[:2]
        print_stats(a, stats(a.read_text(encoding="utf-8")), b, stats(b.read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
