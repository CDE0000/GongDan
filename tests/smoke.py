#!/usr/bin/env python3
"""端到端冒烟测试：造扫描件 -> 拆页裁剪 -> 归组合并 -> 校验。

用法:
    python tests/smoke.py

全部通过返回 0，任一环节失败返回 1。不依赖网络，不触碰真实业务文件。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run(args: list[str], expect: int = 0) -> str:
    print("$", " ".join(os.path.basename(a) if i else a for i, a in enumerate(args)))
    r = subprocess.run([sys.executable] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != expect:
        print(r.stdout)
        print(r.stderr, file=sys.stderr)
        raise SystemExit(f"失败: 退出码 {r.returncode}，预期 {expect}")
    return r.stdout + r.stderr


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="ccl-form-")
    try:
        run([os.path.join(HERE, "make_fixture.py"), "--out", tmp])
        pdf = os.path.join(tmp, "工单.pdf")
        rec = os.path.join(tmp, "records")

        out = run([os.path.join(ROOT, "scripts", "prep.py"), "--pdf", pdf,
                   "--out", os.path.join(tmp, "work"), "--parts", "3",
                   "--sheet-every", "9"])
        assert "9 页 × 3 档 = 27 张" in out, "裁剪数量不符"

        out = run([os.path.join(ROOT, "scripts", "build.py"), "--src", pdf,
                   "--records", rec, "--out", os.path.join(tmp, "out")])
        for expect in ("AB-0000A.pdf", "AB-0000B.pdf", "AB-0000C 预溶罐.pdf",
                       "9 页已归类 + 0 页未归类"):
            assert expect in out, f"缺少预期输出: {expect}"

        out = run([os.path.join(ROOT, "scripts", "verify.py"), "--src", pdf,
                   "--out", os.path.join(tmp, "out"), "--records", rec])
        assert "全部通过" in out, "校验未通过"

        # 日期读不出的页必须落到未归类，且不得进入分组文件
        import json
        truth = json.load(open(os.path.join(rec, "truth.json"), encoding="utf-8"))
        truth["pages"][2]["date"] = None
        bad = os.path.join(tmp, "records", "bad.json")
        json.dump(truth, open(bad, "w", encoding="utf-8"), ensure_ascii=False)
        out = run([os.path.join(ROOT, "scripts", "build.py"), "--src", pdf,
                   "--records", bad, "--out", os.path.join(tmp, "out2")])
        assert "8 页已归类 + 1 页未归类" in out, "未归类分支不符"
        assert os.path.exists(os.path.join(tmp, "out2", "待确认_未归类.pdf")), \
            "未生成待确认文件"

        print("\n结论: 全部通过")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
