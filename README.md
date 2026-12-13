# ccl-dispatch-form-triage

把一叠扫描版《调胶发工单》按胶系拆成「一个胶系一份 PDF、份内按日期升序」的 WorkBuddy 技能。

核心不是 OCR，而是**不猜**：手写日期必须与批号内嵌日期互相印证；读不出的页挂起等人工裁决，绝不塞进排序里。

## 它解决什么

一叠纸质工单扫成 PDF，几十页混着多个胶系，页序完全乱。人工拆档慢、易错，而且没人说得清哪一页的日期是自己看错了还是本来就这么写的。

| 环节 | 做法 |
| --- | --- |
| 取数 | 印刷体胶系 + 手写日期 + 批号内嵌日期，三样同时提取 |
| 识别 | 逐页视觉识别；本地 OCR 只作第二意见 |
| 归组 | 按胶系分组，日期升序，同日按原页码 |
| 校验 | 图像哈希逐页比对，证明页序与页数无误 |
| 交付 | 胶系 PDF + 待确认 PDF + 逐页清单 CSV |

## 安装

在 WorkBuddy 里**新开一个会话**，把下面这句发出去就行，不用打开终端：

> 安装技能：https://github.com/CDE0000/GongDan

它会把这个仓库装进 `~/.workbuddy/skills/ccl-dispatch-form-triage/`，并顺带确认跑脚本要用的 Python 依赖。

**安装完成后：**

1. 直接就能用，不用重开会话——技能清单是每轮重新扫描技能目录的。把 PDF 发过去，说：「把这份调胶发工单按胶系拆开，日期升序，识别不准的单列出来」。
2. 想确认装没装上，说「列出已安装的技能」，列表里有 `ccl-dispatch-form-triage` 就行。
3. 万一当前会话怎么都不认（少见），再新开一个会话兜底；技能的显示名等元数据改动，可能要新会话才刷新。

**碰到问题时：**

| 情况 | 怎么办 |
|---|---|
| 脚本报 `ModuleNotFoundError: No module named 'pymupdf'` | 说一句「装一下 pymupdf」 |
| 只想给某个项目用，不想全局生效 | 说「装到当前项目的 .workbuddy/skills 下」 |
| 不确定装没装成功 | 说「列出已安装的技能」核对 |
| 改了显示名却没生效 | 新开会话，元数据有缓存 |

### 手动安装（可选）

需要自己动手、或想固定版本时：

```bash
git clone https://github.com/CDE0000/GongDan.git
mkdir -p ~/.workbuddy/skills
cp -r GongDan ~/.workbuddy/skills/ccl-dispatch-form-triage
python -m pip install pymupdf
```

Windows 上技能目录是 `C:\Users\<你的用户名>\.workbuddy\skills\`。复制完成后，目录里应当是 `SKILL.md` 与 `references/`、`scripts/`、`tests/` 并列；少一层或多一层都不行。

## 快速跑通

不需要真实业务数据，自带虚构扫描件生成器：

```bash
python tests/smoke.py
```

它会造一份 9 页、三个胶系、日期乱序、有一页批号缺位的扫描件，然后走完拆页 → 裁剪 → 归组 → 校验 → 未归类分支，全部通过才返回 0。

## 目录

```
SKILL.md                  技能本体：流程、纪律、故障对照
references/
  pitfalls.md             8 条实战坑：错位裁剪、1 天差、两读数字、批号不全、跨月、重复归类、文件占用
  ocr-engines.md          为什么视觉优于 OCR；本地引擎故障与冒烟测试要求
  records-schema.md       识别记录的 JSON schema 与三条硬规则
  walkthrough.md          一次 56 页归档的复盘，含口径修正与「如果重做一次」
scripts/
  prep.py                 拆页 + 三档裁剪（页眉/日期窄条/宽幅兜底）+ 速览拼图
  build.py                归一化、分组、按日期升序合并、清单 CSV、待确认分支
  verify.py               图像哈希逐页比对，查页序与漏页
tests/
  make_fixture.py         生成无文字层的虚构扫描件（等效于真实扫描档）
  smoke.py                端到端冒烟测试
```

三个脚本可单独使用，也可以只读 SKILL.md 按流程手工执行。

## 已知边界

- 只读页眉三字段，不识别表内工艺参数与物性数值；
- 面向单张工单一张表的版式，一页多单或跨页续表需先改造；
- 中文手写识别依赖视觉模型，本地 OCR 对手写日期的准确率不足，只用于印刷体胶系的第二意见；
- 分组字段可换成客户、机台、班次，改 `--group-field` 即可，但字段必须在页眉上稳定可读。

## 数据

仓库内所有示例数据均为虚构：胶系 `AB-0000A/B/C`、批号 `DJ2026…`、日期与页数仅用于演示。不含任何真实厂名、客户名或工艺参数。
