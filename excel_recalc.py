#!/usr/bin/env python
"""用 Excel COM 重算 openpyxl 生成的公式并回写缓存值；可导出区域 PNG 预览、核查公式缓存。

用法：
  python -X utf8 excel_recalc.py recalc  <xlsx>                                   # 打开 → 全量重算 → 保存
  python -X utf8 excel_recalc.py verify  <xlsx>                                   # 列出缓存值仍为空的公式单元格
  python -X utf8 excel_recalc.py preview <xlsx> --sheet Sheet1 --range A1:F12 [-o preview.png]

背景：openpyxl 只写公式不写缓存值，pandas / openpyxl(data_only=True) 读出来全是 None，
      必须让 Excel 真正算一遍并保存。本机 Excel 2007（COM 12.0）即可，无需新版 Office。

踩坑：
  - COM 只认绝对路径；用 DispatchEx 起独立实例，别附着到用户已打开的 Excel 上
  - 用完必须 Quit + 释放引用 + gc.collect()，否则后台残留 EXCEL.EXE
  - CopyPicture 粘贴到 ChartObjects 后 Export 的 PNG 尺寸等于区域尺寸（磅），无需再调
  - 目标工作表若处于隐藏状态，ChartObjects.Add 会失败，预览前要临时取消隐藏
"""
from __future__ import annotations

import argparse
import gc
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

XL_SCREEN, XL_BITMAP, XL_SHEET_VISIBLE = 1, 2, -1


def with_workbook(path: Path, readonly: bool, fn) -> None:
    """在独立 Excel 实例里打开工作簿执行 fn，无论成败都关闭实例并释放 COM 引用。"""
    import pythoncom
    import win32com.client as win32

    pythoncom.CoInitialize()
    app = win32.DispatchEx("Excel.Application")
    app.Visible = False
    app.DisplayAlerts = False
    try:
        wb = app.Workbooks.Open(str(path.resolve()), ReadOnly=readonly, UpdateLinks=0)
        try:
            fn(app, wb)
        finally:
            wb.Close(SaveChanges=False)
    finally:
        app.Quit()
        del app
        gc.collect()


def recalc(path: Path) -> None:
    def run(app, wb) -> None:
        app.CalculateFullRebuild()
        wb.Save()

    with_workbook(path, readonly=False, fn=run)
    print(f"已重算并保存: {path}")


def verify(path: Path) -> list[str]:
    """返回缓存值为空的公式单元格；非空即表示 openpyxl / pandas 读不到计算结果。"""
    from openpyxl import load_workbook

    formulas = load_workbook(path, data_only=False)
    cached = load_workbook(path, data_only=True)
    missing: list[str] = []
    for ws in formulas.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    if cached[ws.title][cell.coordinate].value is None:
                        missing.append(f"{ws.title}!{cell.coordinate}")
    return missing


def preview(path: Path, sheet: str, cell_range: str, out_png: Path) -> None:
    def run(app, wb) -> None:
        ws = wb.Worksheets(sheet)
        if not ws.Visible:
            ws.Visible = XL_SHEET_VISIBLE
        rng = ws.Range(cell_range)
        rng.CopyPicture(Appearance=XL_SCREEN, Format=XL_BITMAP)
        chart_obj = ws.ChartObjects().Add(0, 0, rng.Width, rng.Height)
        try:
            chart_obj.Chart.Paste()
            chart_obj.Chart.Export(str(out_png.resolve()), "PNG")
        finally:
            chart_obj.Delete()

    with_workbook(path, readonly=True, fn=run)
    print(out_png)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("recalc", "verify"):
        sub.add_parser(name).add_argument("xlsx", type=Path)
    p = sub.add_parser("preview")
    p.add_argument("xlsx", type=Path)
    p.add_argument("--sheet", required=True)
    p.add_argument("--range", required=True, help="如 A1:F12")
    p.add_argument("-o", "--out", type=Path, help="默认 ./<xlsx名>-preview.png")
    args = parser.parse_args(argv)

    if args.cmd == "recalc":
        recalc(args.xlsx)
    elif args.cmd == "verify":
        missing = verify(args.xlsx)
        if missing:
            print("缓存值为空的公式单元格:")
            print("\n".join(missing))
            sys.exit(1)
        print("全部公式已有缓存值")
    else:
        out = args.out or Path(args.xlsx.stem + "-preview.png")
        preview(args.xlsx, args.sheet, args.range, out)


if __name__ == "__main__":
    main()
