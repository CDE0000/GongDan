#!/usr/bin/env python3
"""拆页 + 三档裁剪，为逐页识别准备素材。

用法:
    python prep.py --pdf 工单.pdf --out work --parts 3
    python prep.py --pdf 工单.pdf --out work --parts 3 --dpi-date 700

产出:
    work/parts/partN.pdf        按页序均分的 N 份
    work/crops/pNNN_hdr.png     整条页眉（建立上下文）
    work/crops/pNNN_date.png    窄条（精读手写日期）
    work/crops/pNNN_big.png     宽幅（错位兜底）
    work/crops/sheet_N.png      速览拼图（可选，人工快速复核）
"""
from __future__ import annotations

import argparse
import os
import sys

try:
    import pymupdf
except ImportError:  # 兼容旧版导入名
    import fitz as pymupdf


def parse_band(text: str, default: tuple[float, float]) -> tuple[float, float]:
    if not text:
        return default
    parts = text.split(",")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("band 格式应为 '上,下'，例如 15,115")
    return float(parts[0]), float(parts[1])


def main() -> int:
    ap = argparse.ArgumentParser(description="扫描工单拆页与页眉裁剪")
    ap.add_argument("--pdf", required=True, help="源 PDF 路径（只读）")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--parts", type=int, default=3, help="拆几份，默认 3（建议 <=3）")
    ap.add_argument("--hdr-band", default="25,100", help="页眉条纵向范围(pt)，默认 25,100")
    ap.add_argument("--date-band", default="38,80", help="日期条纵向范围(pt)，默认 38,80")
    ap.add_argument("--big-band", default="15,115", help="宽幅兜底纵向范围(pt)，默认 15,115")
    ap.add_argument("--date-x", default="28,330", help="日期条横向范围(pt)，默认 28,330")
    ap.add_argument("--dpi-hdr", type=int, default=300)
    ap.add_argument("--dpi-date", type=int, default=600)
    ap.add_argument("--dpi-big", type=int, default=400)
    ap.add_argument("--sheet-every", type=int, default=0,
                    help="每 N 页拼一张速览图，0 表示不生成")
    args = ap.parse_args()

    if args.parts < 1:
        ap.error("--parts 必须 >= 1")

    hdr = parse_band(args.hdr_band, (25, 100))
    dt = parse_band(args.date_band, (38, 80))
    big = parse_band(args.big_band, (15, 115))
    dx = parse_band(args.date_x, (28, 330))

    src = pymupdf.open(args.pdf)
    total = src.page_count
    if total == 0:
        print("源 PDF 没有页面", file=sys.stderr)
        return 1

    parts_dir = os.path.join(args.out, "parts")
    crops_dir = os.path.join(args.out, "crops")
    os.makedirs(parts_dir, exist_ok=True)
    os.makedirs(crops_dir, exist_ok=True)

    # 均分，余数给前面几份
    base, extra = divmod(total, args.parts)
    spans, start = [], 0
    for i in range(args.parts):
        n = base + (1 if i < extra else 0)
        if n == 0:
            continue
        spans.append((start, start + n))
        start += n

    for i, (a, b) in enumerate(spans, 1):
        nd = pymupdf.open()
        nd.insert_pdf(src, from_page=a, to_page=b - 1)
        path = os.path.join(parts_dir, f"part{i}.pdf")
        nd.save(path)
        nd.close()
        print(f"part{i}.pdf  {b - a} 页  全局 {a + 1}-{b}")

    made = 0
    for idx in range(total):
        pg = src[idx]
        num = idx + 1
        w = pg.rect.width
        pg.get_pixmap(dpi=args.dpi_hdr, clip=pymupdf.Rect(0, hdr[0], w, hdr[1])) \
          .save(os.path.join(crops_dir, f"p{num:03d}_hdr.png"))
        pg.get_pixmap(dpi=args.dpi_date, clip=pymupdf.Rect(dx[0], dt[0], dx[1], dt[1])) \
          .save(os.path.join(crops_dir, f"p{num:03d}_date.png"))
        pg.get_pixmap(dpi=args.dpi_big, clip=pymupdf.Rect(0, big[0], w, big[1])) \
          .save(os.path.join(crops_dir, f"p{num:03d}_big.png"))
        made += 3
    print(f"裁剪完成: {total} 页 × 3 档 = {made} 张")

    if args.sheet_every > 0:
        try:
            from PIL import Image
        except ImportError:
            print("未安装 Pillow，跳过速览图", file=sys.stderr)
            return 0
        k = 0
        for s in range(0, total, args.sheet_every):
            chunk = list(range(s, min(s + args.sheet_every, total)))
            imgs = [Image.open(os.path.join(crops_dir, f"p{n + 1:03d}_big.png")) for n in chunk]
            scale = 0.45
            imgs = [img.resize((int(img.width * scale), int(img.height * scale)))
                    for img in imgs]
            cw = max(img.width for img in imgs) + 60
            ch = max(img.height for img in imgs) + 8
            cols = 2
            rows = (len(imgs) + cols - 1) // cols
            canvas = Image.new("RGB", (cw * cols, ch * rows), "white")
            for j, (n, im) in enumerate(zip(chunk, imgs)):
                canvas.paste(im, ((j % cols) * cw + 55, (j // cols) * ch))
            canvas.save(os.path.join(crops_dir, f"sheet_{k}.png"))
            k += 1
        print(f"速览图 {k} 张")

    print(f"\n下一步：把 parts/partN.pdf 分派给子 agent，"
          f"逐页看 crops/pNNN_hdr.png 与 pNNN_date.png，看不清改看 pNNN_big.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
