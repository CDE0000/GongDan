#!/usr/bin/env python3
"""读取识别记录，按分组字段归并、按日期升序合并为 PDF，并输出逐页清单。

用法:
    python build.py --src 工单.pdf --records work/rec/*.json --out 输出目录
    python build.py --src 工单.pdf --records work/rec --out 输出目录 --tolerance 1

设计原则:
    - 日期为 null 的页不进入任何分组文件，留给人工裁决
    - 一个分组值只生成一个 PDF，文件名用该值原样
    - 分组值一律不自动合并（后缀/工序名不同的，交给人判断）
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import json
import os
import re
import sys

try:
    import pymupdf
except ImportError:
    import fitz as pymupdf

SPEC_RE = re.compile(r"([A-Z]{2,3})[-_ ]?(\d{3,4})\s*([A-Z]?)")
PROCESS_WORDS = ("预溶", "半固化", "调胶")


def load_records(paths: list[str]) -> list[dict]:
    files: list[str] = []
    for p in paths:
        if os.path.isdir(p):
            files += sorted(glob.glob(os.path.join(p, "*.json")))
        else:
            files += sorted(glob.glob(p))
    if not files:
        raise SystemExit("没有找到记录文件: " + " ".join(paths))

    rows: list[dict] = []
    for f in files:
        with open(f, encoding="utf-8") as fh:
            data = json.load(fh)
        pages = data.get("pages") or []
        pr = data.get("page_range")
        if pr and len(pages) != (pr[1] - pr[0] + 1):
            print(f"警告: {os.path.basename(f)} 声明 {pr[1] - pr[0] + 1} 页，"
                  f"实际 {len(pages)} 条", file=sys.stderr)
        rows += pages
    return rows


def normalize_spec(raw: str | None, note: str | None) -> str:
    """归一化胶系写法；带工序词的单独成类，不并入主胶系。"""
    if not raw:
        return ""
    t = raw.strip().upper().replace(" ", "").replace("（", "(").replace("）", ")")
    m = SPEC_RE.search(t)
    base = f"{m.group(1)}-{m.group(2)}{m.group(3)}" if m else t
    blob = f"{t}{(note or '').upper()}"
    for w in PROCESS_WORDS:
        if w in blob:
            return f"{base} {w}罐" if w == "预溶" else f"{base} {w}"
    return base


def batch_date(batch: str | None) -> dt.date | None:
    if not batch:
        return None
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", batch)
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description="按分组字段合并扫描工单")
    ap.add_argument("--src", required=True, help="源 PDF（只读）")
    ap.add_argument("--records", nargs="+", required=True, help="记录 JSON 文件或目录")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--group-field", default="spec", help="分组字段，默认 spec")
    ap.add_argument("--date-field", default="date", help="日期字段，默认 date")
    ap.add_argument("--tolerance", type=int, default=1,
                    help="手写日期与批号日期允许相差的天数，超过则标待确认，默认 1")
    ap.add_argument("--pending-name", default="待确认_未归类.pdf",
                    help="未归类页输出文件名")
    args = ap.parse_args()

    rows = load_records(args.records)

    seen: dict[int, int] = {}
    for r in rows:
        p = r.get("page")
        if p in seen:
            print(f"警告: 第 {p} 页出现两次，已保留后者", file=sys.stderr)
        seen[p] = 1

    groups: dict[str, list[dict]] = {}
    pending: list[dict] = []

    for r in rows:
        raw = r.get(args.group_field)
        group = normalize_spec(raw, r.get("note")) if args.group_field == "spec" else (raw or "")
        r["_group"] = group
        r["_flags"] = []

        d = r.get(args.date_field)
        bd = batch_date(r.get("batch"))
        if not d:
            r["_flags"].append(f"日期无法确定（手写为 {r.get('date_raw') or '空'}）")
        elif bd:
            try:
                delta = (dt.date.fromisoformat(d) - bd).days
                r["_delta"] = delta
                if abs(delta) > args.tolerance:
                    r["_flags"].append(
                        f"手写日期 {d} 与批号日期 {bd} 相差 {abs(delta)} 天")
            except ValueError:
                r["_flags"].append(f"日期格式非法: {d}")
        if not group:
            r["_flags"].append("分组字段无法确定")

        if group and d:
            groups.setdefault(group, []).append(r)
        else:
            pending.append(r)

    os.makedirs(args.out, exist_ok=True)
    src = pymupdf.open(args.src)

    listing: list[list] = []
    summary: list[tuple[str, str, int, list[tuple[int, str]], list[dict]]] = []

    for group, items in groups.items():
        items.sort(key=lambda i: (i.get(args.date_field), i["page"]))
        out_pdf = os.path.join(args.out, f"{group}.pdf")
        doc = pymupdf.open()
        for i in items:
            doc.insert_pdf(src, from_page=i["page"] - 1, to_page=i["page"] - 1)
        doc.save(out_pdf)
        doc.close()
        summary.append((group, out_pdf, len(items),
                        [(i["page"], i.get(args.date_field, "")) for i in items],
                        [r for r in items if r["_flags"]]))
        for k, i in enumerate(items, 1):
            note = "; ".join(i["_flags"])
            if i.get("note"):
                note = "; ".join(filter(None, [note, i["note"]]))
            listing.append([group, os.path.basename(out_pdf), k, i["page"],
                            i.get(args.date_field, ""), i.get("batch") or "",
                            i.get("date_raw") or "",
                            "待确认" if i["_flags"] else "已确认", note])

    if pending:
        pend_pdf = os.path.join(args.out, args.pending_name)
        doc = pymupdf.open()
        for i in sorted(pending, key=lambda x: x["page"]):
            doc.insert_pdf(src, from_page=i["page"] - 1, to_page=i["page"] - 1)
        doc.save(pend_pdf)
        doc.close()
        for i in pending:
            listing.append([i.get("_group") or "", args.pending_name, "", i["page"],
                            i.get(args.date_field) or "", i.get("batch") or "",
                            i.get("date_raw") or "", "未归类", "; ".join(i["_flags"])])

    listing.sort(key=lambda x: (x[0], str(x[2]).zfill(4)))
    csv_path = os.path.join(args.out, "文件清单.csv")
    try:
        fh = open(csv_path, "w", newline="", encoding="utf-8-sig")
    except PermissionError:
        csv_path = os.path.join(args.out, "文件清单_v2.csv")
        fh = open(csv_path, "w", newline="", encoding="utf-8-sig")
        print("清单被占用，改写为 文件清单_v2.csv", file=sys.stderr)
    with fh:
        w = csv.writer(fh)
        w.writerow(["分组", "所属文件", "文件内页序", "原PDF页码", "日期",
                    "胶水批号", "手写原文", "状态", "备注"])
        w.writerows(listing)

    print("=== 分组结果 ===")
    for group, path, n, seq, flagged in summary:
        print(f"{group:24s} -> {os.path.basename(path):28s} {n:3d} 页")
        print("    " + " ".join(f"p{p}({d[5:] if d else '?'})" for p, d in seq))
    print(f"\n待确认/未归类: {len(pending)} 页")
    for r in sorted(pending, key=lambda x: x["page"]):
        print(f"  p{r['page']:03d} {r.get('_group') or '?':20s} "
              f"::{'; '.join(r['_flags'])}")
    print(f"\n清单: {csv_path}")
    print(f"合计: {sum(len(v) for v in groups.values())} 页已归类"
          f" + {len(pending)} 页未归类 = {len(rows)} 条记录")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
