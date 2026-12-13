#!/usr/bin/env python3
"""生成一份虚构的扫描工单，用于冒烟测试。

故意做成「扫描件」：先在页面上排版，再整页光栅化成图片写回 PDF，
因此产物没有文字层，和真实扫描件一样只能靠图像识别。

用法:
    python tests/make_fixture.py --out /tmp/fixture
产出:
    fixture/工单.pdf              9 页，三个虚构胶系，日期乱序
    fixture/records/truth.json    与页面一一对应的正确答案，供比对
"""
from __future__ import annotations

import argparse
import json
import os

import pymupdf

# (胶系, 日期, 批号) —— 页序刻意打乱，用来检验排序
PAGES = [
    ("AB-0000A", "2026.11.20", "DJ2026112100001"),
    ("AB-0000B", "2026.11.07", "DJ2026110700002"),
    ("AB-0000C 预溶罐", "2026.11.15", "DJ2026111600003"),
    ("AB-0000A", "2026.10.31", "DJ2026110100004"),
    ("AB-0000B", "2026.11.19", "DJ2026112000005"),
    ("AB-0000C 预溶罐", "2026.11.03", "DJ2026110400006"),
    ("AB-0000A", "2026.11.12", "DJ202611120007"),
    ("AB-0000B", "2026.11.02", "DJ2026110300008"),
    ("AB-0000A", "2026.11.06", None),
]

W, H = 595.2, 841.9


def draw_source(path: str) -> None:
    doc = pymupdf.open()
    for spec, date, batch in PAGES:
        pg = doc.new_page(width=W, height=H)
        pg.insert_text((150, 58), f"调胶发工单（{spec}）", fontname="china-s", fontsize=15)
        pg.insert_text((40, 78), f"日期  {date}", fontname="china-s", fontsize=11)
        if batch:
            pg.insert_text((330, 78), f"胶水批号  {batch}", fontname="china-s", fontsize=10)
        pg.draw_rect(pymupdf.Rect(150, 40, 445, 64), color=(0, 0, 0), width=0.8)
        # 正文内容：只为让页面看起来像表单，识别阶段不需要
        for i in range(12):
            y = 140 + i * 34
            pg.draw_line((40, y), (555, y), color=(0.3, 0.3, 0.3), width=0.5)
            pg.insert_text((48, y + 16), f"项目{i + 1:02d}  数值 ______  备注 ______",
                           fontname="china-s", fontsize=8)
    doc.save(path)
    doc.close()


def rasterize(src: str, dst: str) -> None:
    """整页转图再写回，抹掉文字层，模拟扫描件。"""
    sd = pymupdf.open(src)
    nd = pymupdf.open()
    for pg in sd:
        pix = pg.get_pixmap(dpi=150)
        np_ = nd.new_page(width=W, height=H)
        np_.insert_image(pymupdf.Rect(0, 0, W, H), pixmap=pix)
    nd.save(dst)
    nd.close()
    sd.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/tmp/fixture")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(os.path.join(args.out, "records"), exist_ok=True)

    raw = os.path.join(args.out, "_raw.pdf")
    out = os.path.join(args.out, "工单.pdf")
    draw_source(raw)
    rasterize(raw, out)
    os.remove(raw)

    rows = []
    for i, (spec, date, batch) in enumerate(PAGES, 1):
        iso = date.replace(".", "-")
        y, m, d = [int(x) for x in iso.split("-")]
        rows.append({
            "page": i,
            "spec": spec.split()[0],
            "date": f"{y:04d}-{m:02d}-{d:02d}",
            "date_raw": date,
            "batch": batch,
            "confidence": "high",
            "note": "预溶罐" if "预溶" in spec else "",
        })
    with open(os.path.join(args.out, "records", "truth.json"), "w", encoding="utf-8") as f:
        json.dump({"part": 1, "page_range": [1, len(PAGES)], "pages": rows},
                  f, ensure_ascii=False, indent=1)

    d = pymupdf.open(out)
    print(f"{out}  {d.page_count} 页  文字层字符数={sum(len(p.get_text()) for p in d)}")
    print(f"records/truth.json  {len(rows)} 条")


if __name__ == "__main__":
    main()
