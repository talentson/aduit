"""R161: SFT 数据集生成器。

从知识库 + 案例库 + 历史问答构造监督微调数据:
  - 审计问答对 (instruction/input/output)
  - 法规解读
  - 风险识别
  - 报告片段生成
"""
from __future__ import annotations

import json
import random
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class SFTEntry:
    """单条 SFT 训练样本。"""

    instruction: str
    input: str = ""
    output: str = ""
    system: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "instruction": self.instruction,
            "input": self.input,
            "output": self.output,
            "system": self.system,
            "metadata": self.metadata,
        }

    def to_messages(self) -> list[dict[str, str]]:
        """转为 OpenAI 聊天格式。"""
        msgs: list[dict[str, str]] = []
        if self.system:
            msgs.append({"role": "system", "content": self.system})
        user = self.instruction
        if self.input:
            user = f"{self.instruction}\n\n{self.input}"
        msgs.append({"role": "user", "content": user})
        msgs.append({"role": "assistant", "content": self.output})
        return msgs


# 默认 system prompt
DEFAULT_SYSTEM = (
    "你是一位资深审计专家,精通中国审计法律法规、工程审计、"
    "财务审计、绩效审计,具备丰富的实务经验。请基于事实和法规,"
    "用专业、严谨的语言回答审计相关问题。"
)


class SFTDatasetBuilder:
    """SFT 数据集构建器。"""

    def __init__(self, *, system_prompt: str = DEFAULT_SYSTEM) -> None:
        self.system_prompt = system_prompt
        self.entries: list[SFTEntry] = []

    # ────────────── 知识库 → SFT ──────────────

    def add_from_knowledge(self, items: Iterable[dict]) -> int:
        """从知识库条目生成问答对。"""
        count = 0
        for item in items:
            title = (item.get("title") or "").strip()
            content = (item.get("content") or "").strip()
            category = (item.get("category") or "").strip()
            if not title or not content:
                continue
            # 1. 是什么类
            self.entries.append(SFTEntry(
                instruction=f"请介绍「{title}」相关内容。",
                input=f"类别: {category}",
                output=self._summarize(title, content, category),
                system=self.system_prompt,
                metadata={"source": "knowledge", "type": "definition", "title": title},
            ))
            count += 1
            # 2. 适用情形
            if "适用" in content or "用于" in content:
                self.entries.append(SFTEntry(
                    instruction=f"「{title}」适用于哪些审计场景?",
                    output=self._extract_applicable(content),
                    system=self.system_prompt,
                    metadata={"source": "knowledge", "type": "applicability", "title": title},
                ))
                count += 1
            # 3. 风险/问题类(从 ISSUES/METHODS 类型)
            if category in ("方法", "案例") and ("问题" in content or "违规" in content):
                issues = re.findall(r"([^。,;]{2,20}?(?:问题|违规|违法))", content)
                if issues:
                    self.entries.append(SFTEntry(
                        instruction=f"「{title}」中常见的问题有哪些?",
                        output="\n".join(f"- {i.strip()}" for i in issues[:5]),
                        system=self.system_prompt,
                        metadata={"source": "knowledge", "type": "issues", "title": title},
                    ))
                    count += 1
        return count

    def _extract_case_basic_fields(self, case: dict) -> tuple[str, str, str]:
        name = (
            case.get("name")
            or case.get("title")
            or case.get("case_name")
            or ""
        ).strip()
        desc = (
            case.get("description")
            or case.get("content")
            or case.get("lessons")
            or case.get("summary")
            or ""
        ).strip()
        category = (
            case.get("category")
            or case.get("case_type")
            or case.get("audit_target")
            or ""
        ).strip()
        return name, desc, category

    def _build_case_description(self, case: dict, name: str) -> str:
        parts: list[str] = []
        issues = case.get("issues") or []
        if issues:
            parts.append("问题:" + "; ".join(
                i.get("description", str(i)) if isinstance(i, dict) else str(i)
                for i in issues[:5]
            ))
        regs = case.get("regulations") or []
        if regs:
            parts.append("适用法规:" + ", ".join(regs[:5]))
        methods = case.get("methods") or []
        if methods:
            parts.append("审计方法:" + ", ".join(methods[:5]))
        lessons = case.get("lessons")
        if lessons:
            parts.append("经验:" + lessons)
        return "\n".join(parts) or name

    def _create_analysis_entry(self, name: str, desc: str, category: str) -> SFTEntry:
        return SFTEntry(
            instruction=f"请分析以下审计案例:\n\n{desc[:500]}",
            output=self._analyze_case(name, desc, category),
            system=self.system_prompt,
            metadata={"source": "case", "type": "analysis", "name": name},
        )

    def _create_issues_entry(self, name: str, issues: list) -> SFTEntry:
        issue_lines = [
            f"- {i.get('description', str(i)) if isinstance(i, dict) else str(i)}"
            + (f" (严重程度: {i.get('severity')})" if isinstance(i, dict) and i.get('severity') else "")
            for i in issues[:8]
        ]
        return SFTEntry(
            instruction=f"案例「{name}」中存在哪些主要问题?",
            output="主要问题:\n" + "\n".join(issue_lines),
            system=self.system_prompt,
            metadata={"source": "case", "type": "issues", "name": name},
        )

    def add_from_cases(self, cases: Iterable[dict]) -> int:
        """从案例库生成训练样本。"""
        count = 0
        for case in cases:
            name, desc, category = self._extract_case_basic_fields(case)
            if not name and not desc:
                continue
            if not desc:
                desc = self._build_case_description(case, name)
            if not name:
                name = category or "未知案例"
            self.entries.append(self._create_analysis_entry(name, desc, category))
            count += 1
            issues = case.get("issues") or []
            if issues:
                self.entries.append(self._create_issues_entry(name, issues))
                count += 1
        return count

    def add_qa_pairs(self, pairs: Iterable[dict]) -> int:
        """直接添加 QA 对。"""
        count = 0
        for p in pairs:
            q = (p.get("question") or p.get("instruction") or "").strip()
            a = (p.get("answer") or p.get("output") or "").strip()
            if not q or not a:
                continue
            self.entries.append(SFTEntry(
                instruction=q,
                input=p.get("input", ""),
                output=a,
                system=p.get("system", self.system_prompt),
                metadata=p.get("metadata", {"source": "manual"}),
            ))
            count += 1
        return count

    def add_regulation_interpretation(
        self,
        laws: Iterable[dict],
    ) -> int:
        """从法规生成解读样本。"""
        count = 0
        for law in laws:
            name = (
                law.get("name")
                or law.get("title")
                or ""
            ).strip()
            content = (
                law.get("content")
                or law.get("text")
                or law.get("description")
                or ""
            ).strip()
            if not name or not content:
                continue
            self.entries.append(SFTEntry(
                instruction=f"请解读「{name}」的核心要点。",
                output=self._extract_key_points(content),
                system=self.system_prompt,
                metadata={"source": "regulation", "type": "interpretation", "name": name},
            ))
            count += 1
        return count

    def add_risk_identification(
        self,
        scenarios: Iterable[dict],
    ) -> int:
        """从场景生成风险识别样本。"""
        count = 0
        for sc in scenarios:
            name = (sc.get("name") or "").strip()
            desc = (sc.get("description") or "").strip()
            risks = sc.get("risks", [])
            if not name or not desc or not risks:
                continue
            risk_text = "\n".join(f"- {r}" for r in risks)
            self.entries.append(SFTEntry(
                instruction=f"在「{name}」审计场景中,需要识别哪些风险?\n\n场景描述: {desc}",
                output=f"主要风险点:\n{risk_text}\n\n建议重点关注以上风险,采取相应的审计程序。",
                system=self.system_prompt,
                metadata={"source": "scenario", "type": "risk", "name": name},
            ))
            count += 1
        return count

    def add_report_segments(
        self,
        segments: Iterable[dict],
    ) -> int:
        """从报告片段生成训练样本。"""
        count = 0
        for seg in segments:
            section = (seg.get("section") or "").strip()
            content = (seg.get("content") or "").strip()
            project = (seg.get("project") or "").strip()
            if not section or not content:
                continue
            self.entries.append(SFTEntry(
                instruction=f"请撰写审计报告中「{section}」部分。",
                input=f"项目: {project}\n背景: {seg.get('background', '')}",
                output=content,
                system=self.system_prompt,
                metadata={"source": "report", "type": "writing", "section": section},
            ))
            count += 1
        return count

    # ────────────── 数据增强 ──────────────

    def augment_with_paraphrase(self, ratio: float = 0.3) -> int:
        """简单的同义改写增强。"""
        if not self.entries:
            return 0
        synonyms = {
            "请介绍": ["请说明", "请讲解", "请简述"],
            "适用于": ["可用于", "可以应用在", "常用于"],
            "问题": ["缺陷", "不足", "漏洞"],
            "如何": ["怎样", "怎么"],
            "哪些": ["什么", "哪些方面"],
        }
        added = 0
        target_count = int(len(self.entries) * ratio)
        candidates = [e for e in self.entries if random.random() < 0.5][:target_count]
        for ent in candidates:
            new_inst = ent.instruction
            changed = False
            for src, dests in synonyms.items():
                if src in new_inst and random.random() < 0.5:
                    new_inst = new_inst.replace(src, random.choice(dests), 1)
                    changed = True
            if changed and new_inst != ent.instruction:
                self.entries.append(SFTEntry(
                    instruction=new_inst,
                    input=ent.input,
                    output=ent.output,
                    system=ent.system,
                    metadata={**ent.metadata, "augmented": True},
                ))
                added += 1
        return added

    def deduplicate(self) -> int:
        """去重(基于 instruction+input 哈希)。"""
        seen: set[tuple[str, str]] = set()
        unique: list[SFTEntry] = []
        for ent in self.entries:
            key = (ent.instruction.strip(), ent.input.strip())
            if key in seen:
                continue
            seen.add(key)
            unique.append(ent)
        removed = len(self.entries) - len(unique)
        self.entries = unique
        return removed

    def filter_by_length(self, min_out: int = 10, max_out: int = 4000) -> int:
        """过滤过短或过长的样本。"""
        before = len(self.entries)
        self.entries = [
            e for e in self.entries
            if min_out <= len(e.output) <= max_out
        ]
        return before - len(self.entries)

    def shuffle(self, seed: int = 42) -> None:
        """随机打乱。"""
        rng = random.Random(seed)
        rng.shuffle(self.entries)

    # ────────────── 导出 ──────────────

    def stats(self) -> dict[str, Any]:
        """数据集统计。"""
        if not self.entries:
            return {"count": 0}
        out_lens = [len(e.output) for e in self.entries]
        inst_lens = [len(e.instruction) for e in self.entries]
        type_counter: Counter[str] = Counter()
        for e in self.entries:
            t = e.metadata.get("type", "unknown")
            type_counter[t] += 1
        return {
            "count": len(self.entries),
            "total_output_chars": sum(out_lens),
            "avg_output_chars": sum(out_lens) // len(self.entries),
            "max_output_chars": max(out_lens),
            "min_output_chars": min(out_lens),
            "avg_instruction_chars": sum(inst_lens) // len(self.entries),
            "type_distribution": dict(type_counter.most_common()),
        }

    def export_jsonl(self, path: str | Path) -> int:
        """导出为 JSONL。"""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8") as f:
            for e in self.entries:
                f.write(json.dumps(e.to_dict(), ensure_ascii=False) + "\n")
        return len(self.entries)

    def export_chat_jsonl(self, path: str | Path) -> int:
        """导出为 OpenAI Chat 格式 JSONL。"""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8") as f:
            for e in self.entries:
                f.write(json.dumps(
                    {"messages": e.to_messages()},
                    ensure_ascii=False,
                ) + "\n")
        return len(self.entries)

    def export_alpaca(self, path: str | Path) -> int:
        """导出为 Alpaca 格式。"""
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8") as f:
            for e in self.entries:
                f.write(json.dumps({
                    "instruction": e.instruction,
                    "input": e.input,
                    "output": e.output,
                }, ensure_ascii=False) + "\n")
        return len(self.entries)

    # ────────────── 辅助 ──────────────

    def _summarize(self, title: str, content: str, category: str) -> str:
        text = re.sub(r"\s+", " ", content).strip()
        # 截取关键句
        sentences = re.split(r"[。!?;]", text)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 10]
        if not sentences:
            return f"「{title}」: {text[:300]}"
        # 取前 3 句
        summary = "。".join(sentences[:3]) + ("。" if sentences else "")
        prefix = f"「{title}」属于{category}类知识。" if category else f"「{title}」"
        return f"{prefix}\n\n{summary[:500]}"

    def _extract_applicable(self, content: str) -> str:
        # 找含"适用"或"用于"的句子
        sents = re.split(r"[。;]", content)
        applicable = [s.strip() for s in sents if ("适用" in s or "用于" in s)]
        if not applicable:
            return "适用于相关审计业务的开展。"
        return "适用场景:\n" + "\n".join(f"- {s}" for s in applicable[:5])

    def _analyze_case(self, name: str, desc: str, category: str) -> str:
        text = re.sub(r"\s+", " ", desc).strip()
        return (
            f"## 案例分析: {name}\n\n"
            f"**类别**: {category or '未分类'}\n\n"
            f"**背景概述**: {text[:400]}\n\n"
            f"**审计要点**:\n"
            f"- 核查相关程序合规性\n"
            f"- 评估问题严重程度\n"
            f"- 追溯责任主体\n"
            f"- 落实整改建议\n"
        )

    def _extract_key_points(self, content: str) -> str:
        sents = re.split(r"[。;]", content)
        sents = [s.strip() for s in sents if len(s.strip()) > 8]
        if not sents:
            return content[:500]
        return "核心要点:\n" + "\n".join(f"- {s}" for s in sents[:8])
