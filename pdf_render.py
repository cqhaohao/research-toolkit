#!/usr/bin/env python
"""PDF 页面渲染与插图提取（基于 PyMuPDF）。

用法：
  python -X utf8 pdf_render.py render  <pdf> [-o out_dir] [-p 1-3,5] [--dpi 110]
  python -X utf8 pdf_render.py figures <pdf> [-o out_dir] [-p 1-3,5] [--dpi 200] [--gap 30] [--min-size 40]

render  ：整页渲染成 PNG。工具链缺 pdftoppm、Read 工具读不了 PDF 页面时的最省事替代。
figures ：提取每页插图。以嵌入图片与矢量绘图为"种子"，彼此距离不超过 gap 的种子闭包合并后裁剪，
          按阅读顺序编号输出，适合从标准 / 论文里批量抓插图。

踩坑：
  - 页数以 fitz.open().page_count 为准，pdfinfo 等工具对部分文件会报错或漏页
  - 表格线、下划线也是 drawing，太细的必须过滤，否则整页被合并成一张"插图"
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:  # 非 UTF-8 控制台且 Python 不支持 reconfigure
    pass

import fitz  # PyMuPDF  # noqa: E402

THIN_EDGE_PT = 5.0  # 宽或高小于此值的 drawing 视为线条（表格线 / 下划线），不作为插图种子


def parse_pages(spec: str, count: int) -> list[int]:
    """'1-3,5' -> [0, 1, 2, 4]；空串 -> 全部页。越界直接退出，页数以 fitz 为准。"""
    if not spec.strip():
        return list(range(count))
    ids: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            lo, hi = part.split("-", 1)
            ids.update(range(int(lo) - 1, int(hi)))
        else:
            ids.add(int(part) - 1)
    bad = [i + 1 for i in ids if i < 0 or i >= count]
    if bad:
        sys.exit(f"页码越界 {bad}，该文件共 {count} 页")
    return sorted(ids)


def render(pdf: Path, out_dir: Path, pages: str, dpi: int) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    with fitz.open(str(pdf)) as doc:
        for pid in parse_pages(pages, doc.page_count):
            pix = doc[pid].get_pixmap(dpi=dpi)
            target = out_dir / f"{pdf.stem}-p{pid + 1:03d}.png"
            pix.save(target)
            written.append(target)
    return written


def inflate(rect: fitz.Rect, gap: float) -> fitz.Rect:
    return fitz.Rect(rect.x0 - gap, rect.y0 - gap, rect.x1 + gap, rect.y1 + gap)


def merge_closure(rects: list[fitz.Rect], gap: float) -> list[fitz.Rect]:
    """闭包合并：反复把与当前矩形（膨胀 gap 后）相交的矩形并入，直到一轮无变化。"""
    merged = True
    while merged:
        merged = False
        out: list[fitz.Rect] = []
        while rects:
            cur = rects.pop()
            i = 0
            while i < len(rects):
                if inflate(cur, gap).intersects(rects[i]):
                    cur = cur | rects.pop(i)
                    merged = True
                else:
                    i += 1
            out.append(cur)
        rects = out
    return rects


def page_seeds(page: fitz.Page) -> list[fitz.Rect]:
    seeds = [fitz.Rect(info["bbox"]) for info in page.get_image_info()]
    for drawing in page.get_drawings():
        rect = drawing["rect"]
        if rect.width >= THIN_EDGE_PT and rect.height >= THIN_EDGE_PT:
            seeds.append(rect)
    return seeds


def reading_order(rects: list[fitz.Rect]) -> list[fitz.Rect]:
    """同一"行"内按 x 排、行间按 y 排；y 先按 20pt 聚簇，避免细小抖动导致乱序。"""
    return sorted(rects, key=lambda r: (round(r.y0 / 20), r.x0))


def figures(
    pdf: Path, out_dir: Path, pages: str, dpi: int, gap: float, min_size: float
) -> list[tuple[Path, fitz.Rect]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    results: list[tuple[Path, fitz.Rect]] = []
    with fitz.open(str(pdf)) as doc:
        for pid in parse_pages(pages, doc.page_count):
            page = doc[pid]
            boxes = [box & page.rect for box in merge_closure(page_seeds(page), gap)]
            boxes = [box for box in boxes if box.width >= min_size and box.height >= min_size]
            for idx, box in enumerate(reading_order(boxes), 1):
                pix = page.get_pixmap(dpi=dpi, clip=box)
                target = out_dir / f"{pdf.stem}-p{pid + 1:03d}-fig{idx:02d}.png"
                pix.save(target)
                results.append((target, box))
    return results


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name, dpi in (("render", 110), ("figures", 200)):
        p = sub.add_parser(name)
        p.add_argument("pdf", type=Path)
        p.add_argument("-o", "--out-dir", type=Path, help="默认 ./<pdf名>-<子命令>/")
        p.add_argument("-p", "--pages", default="", help="页码，如 1-3,5；留空为全部")
        p.add_argument("--dpi", type=int, default=dpi)
        if name == "figures":
            p.add_argument("--gap", type=float, default=30.0, help="种子合并距离（pt），默认 30")
            p.add_argument("--min-size", type=float, default=40.0, help="插图最小边长（pt），小于则丢弃")
    args = parser.parse_args(argv)

    out_dir = args.out_dir or Path.cwd() / f"{args.pdf.stem}-{args.cmd}"
    if args.cmd == "render":
        for path in render(args.pdf, out_dir, args.pages, args.dpi):
            print(path)
    else:
        for path, box in figures(args.pdf, out_dir, args.pages, args.dpi, args.gap, args.min_size):
            print(f"{path}\t{box}")


if __name__ == "__main__":
    main()
