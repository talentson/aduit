"""从真实业务根生成**可入库**的脱敏夹具（M6-C1）。

只读 `D:\\审计业务`，只把契约范围内的 CSV（项目台账、三张案级台账、三份字典、
资料类别编码）搬进 `tests/engine/fixtures/case_desensitized/`。案卷正文、底稿、
报告、日志、知识库一律不碰。

三条硬要求：
1. **确定性**：同样的源根跑两遍必须逐字节相同。脚本里没有 random/time/uuid。
2. **形状优先**：编号列、值域列、表头一字不改；只动身份列与自由文本。
3. **可复核**：每个文件算 sha256 写进 `MANIFEST.sha256`；`--check` 在 CI 上
   不需要真业务根也能证明夹具没漂。

退出码：0 成功 / 3 源根不存在 / 4 形状不符或校验失败。
stdout 只打 ASCII 计数行（本机控制台是 GBK 代码页）。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from auditengine import bootstrap, csvstore, lib  # noqa: E402

DEFAULT_OUT = REPO / "tests" / "engine" / "fixtures" / "case_desensitized"
MANIFEST = "MANIFEST.sha256"
# 真根里出现过、且绝不该出现在仓内的串。测试文件与生成器共用这一份。
REAL_TOKENS = ("景德镇", "雨污分流", "PPP")
TOKEN_REPLACEMENTS = {"景德镇": "某市", "雨污分流": "某工程", "PPP": "某模式"}
PERSON_COLUMNS = ("责任人", "审计组长", "主审", "成员")


def _ascii(text: object) -> str:
    return str(text).encode("ascii", "backslashreplace").decode("ascii")


def _read(path: Path, header: list[str]) -> list[dict]:
    return lib.read_csv(path, header)


def _mask_text(text: str) -> str:
    """保留长度与标点/数字形状：汉字换成 `字`，其余字符原样。"""
    return "".join("字" if "\u4e00" <= ch <= "\u9fff" else ch for ch in str(text))


def _scrub(text: str, deny: list[tuple[str, str]]) -> str:
    out = str(text)
    for token, repl in deny:
        out = out.replace(token, repl)
    return out


def _deny_list(projects: list[dict]) -> list[tuple[str, str]]:
    """身份串 -> 占位串。长的先替换，避免短串先把长串切碎。"""
    pairs: dict[str, str] = dict(TOKEN_REPLACEMENTS)
    for idx, row in enumerate(projects, 1):
        name = row.get("项目名称", "")
        unit = row.get("被审计单位", "")
        if name:
            pairs[name] = f"【脱敏】项目{idx:02d}"
        if unit:
            pairs[unit] = f"脱敏单位{idx:02d}"
        # 项目名里的地名（截至“市”）单独兜一层，防止只出现在别的列里。
        if "市" in name:
            place = name.split("市", 1)[0] + "市"
            pairs.setdefault(place, "某市")
    return sorted(pairs.items(), key=lambda kv: -len(kv[0]))


def _case_dirs(src: Path, projects: list[dict]) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for row in projects:
        code = row["项目编号"]
        found = [p for p in sorted(src.glob(f"{code}_*")) if p.is_dir()]
        if not found:
            raise ValueError(f"项目编号 {code} 没有对应目录（{code}_* glob 为空）")
        out[code] = found[0]
    return out


def _project_rows(projects: list[dict], dir_names: dict[str, str], deny) -> list[dict]:
    out = []
    for idx, row in enumerate(projects, 1):
        new = {k: _scrub(v, deny) for k, v in row.items()}
        new["项目名称"] = f"【脱敏】{row.get('审计类型', '其他')}样案{idx:02d}"
        new["被审计单位"] = f"脱敏单位{idx:02d}"
        new["项目目录"] = dir_names[row["项目编号"]]
        for col in PERSON_COLUMNS:
            if new.get(col):
                new[col] = f"脱敏人员{idx:02d}"
        out.append(new)
    return out


def _item_rows(rows: list[dict], deny) -> list[dict]:
    person_map: dict[str, str] = {}
    out = []
    for row in rows:
        new = {k: _scrub(v, deny) for k, v in row.items()}
        new["事项名称"] = _mask_text(new.get("事项名称", ""))
        who = row.get("责任人", "")
        if who:
            person_map.setdefault(who, f"脱敏人员{len(person_map) + 1:02d}")
            new["责任人"] = person_map[who]
        out.append(new)
    return out


def _issue_rows(rows: list[dict], *, project_name: str, unit: str, area_map: dict[str, str],
                deny) -> list[dict]:
    out = []
    for idx, row in enumerate(rows, 1):
        new = {k: _scrub(v, deny) for k, v in row.items()}
        code = row.get("问题编号", "")
        new["项目名称"] = project_name
        new["责任单位"] = unit
        new["实施机构"] = f"脱敏机构{idx:02d}"
        new["所属区域"] = area_map.get(row.get("所属区域", ""), "脱敏区域00")
        new["问题标题"] = f"脱敏问题{code}"
        new["事实描述"] = "×" * len(row.get("事实描述", ""))
        new["事实描述（初稿）"] = "×" * len(row.get("事实描述（初稿）", ""))
        out.append(new)
    return out


def _evidence_rows(rows: list[dict], deny) -> list[dict]:
    out = []
    for idx, row in enumerate(rows, 1):
        new = {k: _scrub(v, deny) for k, v in row.items()}
        code = row.get("证据编号", "")
        new["证据名称"] = f"脱敏证据{code}"
        new["证明事项"] = f"脱敏证明{code}"
        new["文件路径"] = f"03_实施/证据/{idx:02d}.pdf"
        out.append(new)
    return out


def _dict_rows(rows: list[dict], deny, *, text_columns=()) -> list[dict]:
    out = []
    for row in rows:
        new = {k: _scrub(v, deny) for k, v in row.items()}
        for col in text_columns:
            if col in new:
                new[col] = _mask_text(new[col])
        out.append(new)
    return out


def _write_manifest(out: Path) -> int:
    lines = []
    for path in sorted(p for p in out.rglob("*") if p.is_file() and p.name != MANIFEST):
        rel = path.relative_to(out).as_posix()
        lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {rel}")
    (out / MANIFEST).write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return len(lines)


def _augment_shapes(cases: dict[str, dict], codes: list[str]) -> None:
    """补足真案里缺少的三种形状（跨项目重号 / 空链接列 / 金额写文本）。

    真根今天只有 2026-100 有问题与证据，另两案只有事项。只搬真数据会让
    “真案臂”退化成单案单号，跨项目重号这条要测的性质反而没了。这里在
    2026-101 上补一条问题与一件证据（编号沿用 WT-001 / ZJ-001，链接列留空），
    金额写成 `2.3万`。补的行全部是脱敏后的形状，不含任何真实正文。
    """
    donor = cases.get("2026-100")
    target = cases.get("2026-101")
    if not donor or not target or not donor["issues"] or not donor["evidence"]:
        return
    if target["issues"]:
        return
    issue = dict(donor["issues"][0])
    issue["项目名称"] = target["project_name"]
    issue["来源事项"] = ""
    issue["问题标题"] = f"脱敏问题{issue.get('问题编号', '')}"
    issue["涉及金额"] = "2.3万"
    target["issues"].append(issue)
    ev = dict(donor["evidence"][0])
    ev["问题编号"] = ""
    ev["证据名称"] = f"脱敏证据{ev.get('证据编号', '')}"
    ev["证明事项"] = f"脱敏证明{ev.get('证据编号', '')}"
    target["evidence"].append(ev)


def _build(src: Path, out: Path) -> dict:
    projects = _read(src / csvstore.PROJECT_FILE, lib.PROJECT_HEADER)
    if not projects:
        raise ValueError("项目台账为空：无法生成有形状的夹具")
    dirs = _case_dirs(src, projects)
    deny = _deny_list(projects)

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    bootstrap.bootstrap_root(out)
    # 夹具不重复携带 28 份官方模板；它们已在 auditengine/resources/ 里。
    for p in (out / "_系统" / "模板").glob("*.docx"):
        p.unlink()

    dir_names = {row["项目编号"]: f"{row['项目编号']}_脱敏单位{idx:02d}_{lib.TYPE_SHORT[row['审计类型']]}"
                 for idx, row in enumerate(projects, 1)}
    for idx, row in enumerate(projects, 1):
        proj = bootstrap.ensure_project(out, row["项目编号"], f"脱敏单位{idx:02d}", row["审计类型"])
        card = bootstrap.project_card_text({
            "项目编号": row["项目编号"],
            "项目名称": f"【脱敏】{row['审计类型']}样案{idx:02d}",
            "被审计单位": f"脱敏单位{idx:02d}",
            "审计类型": row["审计类型"],
            "联网授权": row.get("联网授权", "否"),
            "密级": row.get("密级", "内部"),
        })
        (proj / "00_项目信息.md").write_text(card, encoding="utf-8")
        dir_names[row["项目编号"]] = proj.name

    lib.write_csv(out / csvstore.PROJECT_FILE,
                  _project_rows(projects, dir_names, deny), lib.PROJECT_HEADER)

    area_map = {}
    for code in dirs:
        for issue in _read(dirs[code] / "问题台账.csv", lib.ISSUE_HEADER):
            area = issue.get("所属区域", "")
            if area and area not in area_map:
                area_map[area] = f"脱敏区域{len(area_map) + 1:02d}"

    cases: dict[str, dict] = {}
    for idx, row in enumerate(projects, 1):
        code = row["项目编号"]
        raw_items = _read(dirs[code] / "事项清单.csv", lib.ITEM_HEADER)
        raw_issues = _read(dirs[code] / "问题台账.csv", lib.ISSUE_HEADER)
        raw_ev = _read(dirs[code] / "证据台账.csv", lib.EVIDENCE_HEADER)
        cases[code] = {
            "project_name": f"【脱敏】{row['审计类型']}样案{idx:02d}",
            "unit": f"脱敏单位{idx:02d}",
            "items": _item_rows(raw_items, deny),
            "issues": _issue_rows(raw_issues, project_name=f"【脱敏】{row['审计类型']}样案{idx:02d}",
                                  unit=f"脱敏单位{idx:02d}", area_map=area_map, deny=deny),
            "evidence": _evidence_rows(raw_ev, deny),
        }

    _augment_shapes(cases, list(dirs))
    for code, data in cases.items():
        proj = out / dir_names[code]
        lib.write_csv(proj / "事项清单.csv", data["items"], lib.ITEM_HEADER)
        lib.write_csv(proj / "问题台账.csv", data["issues"], lib.ISSUE_HEADER)
        lib.write_csv(proj / "证据台账.csv", data["evidence"], lib.EVIDENCE_HEADER)

    d = out / lib.DICT_DIR
    sd = src / lib.DICT_DIR
    item_name = next(iter(sorted(sd.glob(lib.ITEM_DICT_GLOB)))).name
    lib.write_csv(d / item_name,
                  _dict_rows(_read(sd / item_name, lib.ITEM_DICT_HEADER), deny,
                             text_columns=("审计事项", "事项说明")),
                  lib.ITEM_DICT_HEADER)
    lib.write_csv(d / "类别登记.csv",
                  _dict_rows(_read(sd / "类别登记.csv", lib.CATEGORY_HEADER), deny),
                  lib.CATEGORY_HEADER)
    lib.write_csv(d / "辅助词表.csv",
                  _dict_rows(_read(sd / "辅助词表.csv", lib.AUX_HEADER), deny),
                  lib.AUX_HEADER)
    lib.write_csv(out / "_系统" / lib.DATA_CATEGORY_HEADER_FILE,
                  _dict_rows(_read(src / "_系统" / lib.DATA_CATEGORY_HEADER_FILE,
                                   lib.DATA_CATEGORY_HEADER), deny),
                  lib.DATA_CATEGORY_HEADER)

    # 日志带时间戳，逐字节重建必然漂；夹具只留形状，不留运行痕迹。
    log_dir = out / "_系统" / "日志"
    if log_dir.is_dir():
        for p in log_dir.rglob("*"):
            if p.is_file():
                p.unlink()

    # 夹具必须与 git 的检出口径一致：git 会把 CRLF 折成 LF，若清单按 CRLF 算，
    # 干净检出上 `--check` 必红。这里统一落 LF，再算 sha256。
    for p in out.rglob("*"):
        if p.is_file() and p.suffix.lower() in {".csv", ".md", ".sha256"}:
            p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))

    files = _write_manifest(out)
    rows = sum(len(v["items"]) + len(v["issues"]) + len(v["evidence"]) for v in cases.values())
    return {"files": files, "cases": len(cases), "rows": rows}


def _tree_bytes(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _check_manifest(out: Path) -> int:
    manifest = out / MANIFEST
    if not manifest.is_file():
        print("error: manifest missing", file=sys.stderr)
        return 4
    bad = []
    recorded = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, rel = line.split("  ", 1)
        recorded[rel] = digest
    for rel, digest in recorded.items():
        path = out / rel
        if not path.is_file():
            bad.append(f"missing {rel}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            bad.append(f"drift {rel}")
    for rel in _tree_bytes(out):
        if rel != MANIFEST and rel not in recorded:
            bad.append(f"extra {rel}")
    if bad:
        print("fixture check failed: " + "; ".join(_ascii(x) for x in bad[:8]), file=sys.stderr)
        return 4
    print(f"fixture check ok files={len(recorded)}")
    return 0


def _check_rebuild(src: Path, out: Path) -> int:
    with tempfile.TemporaryDirectory(prefix="desens_check_") as tmp:
        fresh = Path(tmp) / "fixture"
        _build(src, fresh)
        left, right = _tree_bytes(out), _tree_bytes(fresh)
        if left.keys() != right.keys():
            print(f"fixture drift: only-left={sorted(left.keys() - right.keys())[:5]} "
                  f"only-right={sorted(right.keys() - left.keys())[:5]}", file=sys.stderr)
            return 4
        bad = [rel for rel in left if left[rel] != right[rel]]
        if bad:
            print("fixture drift: " + ", ".join(_ascii(x) for x in bad[:8]), file=sys.stderr)
            return 4
    print("fixture rebuild identical")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="build the desensitized real-case fixture")
    parser.add_argument("--src", default=str(lib.DEFAULT_ROOT), help="business root (read-only)")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="fixture output directory")
    parser.add_argument("--check", action="store_true", help="verify the fixture instead of writing")
    parser.add_argument("--rebuild-check", action="store_true",
                        help="with --check and a live source root: rebuild and compare byte-for-byte")
    args = parser.parse_args(argv)

    src, out = Path(args.src), Path(args.out)
    if args.check:
        if args.rebuild_check:
            if not src.is_dir():
                print(f"error: business root missing: {_ascii(src)}", file=sys.stderr)
                return 3
            return _check_rebuild(src, out)
        return _check_manifest(out)
    if not src.is_dir():
        print(f"error: business root missing: {_ascii(src)}", file=sys.stderr)
        return 3
    try:
        stats = _build(src, out)
    except (ValueError, lib.HeaderError) as exc:
        print(f"error: {_ascii(exc)}", file=sys.stderr)
        return 4
    print(f"desensitized files={stats['files']} cases={stats['cases']} rows={stats['rows']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
