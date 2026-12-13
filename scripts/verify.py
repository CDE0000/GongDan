#!/usr/bin/env python3
"""校验输出：逐页图像哈希比对，证明页序与页数正确、原件无遗漏。

用法:
    python verify.py --src 工单.pdf --out 输出目录 --records work/rec/*.json

原理:
    把源文件每页渲染成 36dpi 小图取哈希，建立「哈希 -> 原页码」表；
    再把输出文件逐页渲染取哈希反查。合并工具不报错不代表页序正确，必须验。
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import sys

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build import load_records, normalize_spec  # noqa: E402


def page_hash(pg, dpi: int = 36) -> str:
    pix = pg.get_pixmap(dpi=dpi)
    return hashlib.md5(pix.samples).hexdigest()[:12]


def main() -> int:
    ap = argparse.ArgumentParser(description="校验合并结果的页序与页数")
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--records", nargs="+", required=True)
    ap.add_argument("--group-field", default="spec")
    ap.add_argument("--date-field", default="date")
    args = ap.parse_args()

    src = pymupdf.open(args.src)
    index = {}
    for i in range(src.page_count):
        index[page_hash(src[i])] = i + 1
    print(f"源文件 {src.page_count} 页，唯一页面 {len(index)} 个")

    rows = load_records(args.records)
    groups: dict[str, list[dict]] = {}
    for r in rows:
        g = normalize_spec(r.get(args.group_field), r.get("note")) \
            if args.group_field == "spec" else (r.get(args.group_field) or "")
        if g and r.get(args.date_field):
            groups.setdefault(g, []).append(r)

    ok_all = True
    covered: set[int] = set()
    for g, items in groups.items():
        items.sort(key=lambda i: (i[args.date_field], i["page"]))
        expect = [i["page"] for i in items]
        covered |= set(expect)
        pdf = os.path.join(args.out, f"{g}.pdf")
        if not os.path.exists(pdf):
            print(f"{g:24s} 缺失: {pdf}", file=sys.stderr)
            ok_all = False
            continue
        d = pymupdf.open(pdf)
        got = [index.get(page_hash(p), 0) for p in d]
        ok = got == expect
        ok_all &= ok
        size = os.path.getsize(pdf) / 1048576
        print(f"{os.path.basename(pdf):28s} 页数={d.page_count:3d} "
              f"预期={len(expect):3d} 页序={'OK' if ok else '错误'} {size:.2f}MB")
        if not ok:
            print(f"  预期 {expect}")
            print(f"  实际 {got}")
        d.close()

    missing = sorted(set(range(1, src.page_count + 1)) - covered)
    print(f"\n未进入任何分组文件的页: {missing if missing else '无'}")
    print("结论:", "全部通过" if (ok_all and not missing) else "有问题，需排查")
    return 0 if (ok_all and not missing) else 1


if __name__ == "__main__":
    raise SystemExit(main())
