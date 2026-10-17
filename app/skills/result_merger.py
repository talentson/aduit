"""审计技能智能融合Agent - 结果融合器

负责合并多个技能执行结果，去重、冲突检测、专家视角整合，生成最终响应。
"""
from __future__ import annotations

from typing import Any

from app.core.logging import get_logger
from app.skills.base import SkillResult
from app.skills.execution_context import ExecutionContext

logger = get_logger("audit.skills.merger")


class ResultMerger:
    def __init__(self):
        pass

    def merge(self, results: list[SkillResult], context: ExecutionContext | None = None) -> SkillResult:
        if not results:
            return SkillResult.fail("无执行结果可融合")

        successful_results = [r for r in results if r.success]
        failed_results = [r for r in results if not r.success]

        if not successful_results:
            return SkillResult.fail(
                f"所有{len(results)}个技能执行失败",
                {"failed_count": len(failed_results)}
            )

        merged_data = self._merge_data(successful_results)
        merged_issues = self._merge_issues(successful_results)
        merged_data["issues"] = merged_issues

        all_skills = []
        all_actions = []
        all_suggestions = []
        all_enhancements = []
        expert_perspective = None

        total_confidence = 0.0
        confidence_count = 0
        total_duration = 0

        for r in successful_results:
            all_skills.extend(r.skills_used)
            all_actions.extend(r.actions)
            all_suggestions.extend(r.suggestions)
            total_duration += r.duration_ms
            if r.confidence > 0:
                total_confidence += r.confidence
                confidence_count += 1

            for k, v in r.data.items():
                if k.startswith("_enhance_") and isinstance(v, dict):
                    enhance_info = {
                        "skill_id": k.replace("_enhance_", "").split("_")[0],
                        "summary": r.response[:200] if r.response else "执行成功",
                    }
                    all_enhancements.append(enhance_info)

            if "expert_perspective" in r.data:
                expert_perspective = r.data["expert_perspective"]
            if context and context.expert_perspective:
                expert_perspective = context.expert_perspective

        if expert_perspective:
            merged_data["expert_perspective"] = expert_perspective

        if all_enhancements:
            merged_data["auto_enhancements"] = all_enhancements

        avg_confidence = total_confidence / confidence_count if confidence_count > 0 else 0.7

        final_response = self._build_final_response(
            successful_results,
            merged_issues,
            expert_perspective,
            all_enhancements,
            context,
        )

        if failed_results:
            all_suggestions.append(f"注：{len(failed_results)}个辅助技能执行失败，结果可能不完整")

        if context:
            merged_data["execution_trace"] = context.get_execution_trace_dicts()
            merged_data["scene"] = context.scene
            merged_data["total_duration_ms"] = context.get_elapsed_ms()

        merged_data["success_count"] = len(successful_results)
        merged_data["failed_count"] = len(failed_results)

        risk_level = "low"
        high_count = sum(1 for i in merged_issues if (i.get("severity") or "").lower() == "high")
        medium_count = sum(1 for i in merged_issues if (i.get("severity") or "").lower() == "medium")
        if high_count > 0:
            risk_level = "high"
        elif medium_count > 0:
            risk_level = "medium"
        merged_data["risk_level"] = risk_level
        merged_data["total_issues"] = len(merged_issues)
        merged_data["high_severity_count"] = high_count
        merged_data["medium_severity_count"] = medium_count

        return SkillResult(
            success=True,
            data=merged_data,
            response=final_response,
            actions=list(dict.fromkeys(all_actions)),
            suggestions=list(dict.fromkeys(all_suggestions)),
            skills_used=list(dict.fromkeys(all_skills)),
            confidence=avg_confidence,
            duration_ms=total_duration,
        )

    def _merge_data(self, results: list[SkillResult]) -> dict[str, Any]:
        merged: dict[str, Any] = {}
        for r in results:
            for k, v in r.data.items():
                if k == "issues":
                    continue
                if k in merged:
                    if isinstance(merged[k], list) and isinstance(v, list):
                        merged[k].extend(v)
                    elif isinstance(merged[k], dict) and isinstance(v, dict):
                        merged[k].update(v)
                    else:
                        merged[f"{k}_alt"] = v
                else:
                    merged[k] = v
        for k in merged:
            if isinstance(merged[k], list):
                merged[k] = self._deduplicate_list(merged[k])
        return merged

    def _merge_issues(self, results: list[SkillResult]) -> list[dict[str, Any]]:
        all_issues: list[dict[str, Any]] = []
        seen_keys: set[str] = set()

        for r in results:
            issues = r.data.get("issues", [])
            if not issues:
                for k, v in r.data.items():
                    if k.startswith("_enhance_") and isinstance(v, dict):
                        issues.extend(v.get("issues", []))

            for issue in issues:
                issue_name = str(issue.get("issue", "")).strip()
                if not issue_name:
                    continue
                key = self._issue_key(issue)
                if key in seen_keys:
                    existing = next(
                        (i for i in all_issues if self._issue_key(i) == key),
                        None
                    )
                    if existing:
                        if not existing.get("regulation_basis") and issue.get("regulation_basis"):
                            existing["regulation_basis"] = issue["regulation_basis"]
                        if not existing.get("amount") and issue.get("amount"):
                            existing["amount"] = issue["amount"]
                        if (issue.get("severity") == "high" and
                            existing.get("severity") != "high"):
                            existing["severity"] = "high"
                        sources = existing.get("sources", [existing.get("source", "rule_engine")])
                        new_source = issue.get("source", "unknown")
                        if new_source not in sources:
                            sources.append(new_source)
                        existing["sources"] = sources
                    continue
                seen_keys.add(key)
                issue_copy = dict(issue)
                issue_copy["sources"] = [issue.get("source", "unknown")]
                all_issues.append(issue_copy)

        severity_order = {"high": 0, "medium": 1, "low": 2}
        all_issues.sort(key=lambda x: severity_order.get((x.get("severity") or "low").lower(), 3))
        return all_issues

    def _issue_key(self, issue: dict[str, Any]) -> str:
        name = str(issue.get("issue", "")).strip().lower()
        category = str(issue.get("category", "")).strip().lower()
        return f"{category}:{name[:40]}"

    def _deduplicate_list(self, items: list[Any]) -> list[Any]:
        seen = set()
        result = []
        for item in items:
            try:
                key = str(item)[:100] if isinstance(item, (dict, list)) else item
                if key not in seen:
                    seen.add(key)
                    result.append(item)
            except Exception:
                result.append(item)
        return result

    def _build_final_response(
        self,
        results: list[SkillResult],
        issues: list[dict[str, Any]],
        expert_perspective: str | None,
        enhancements: list[dict[str, Any]],
        context: ExecutionContext | None,
    ) -> str:
        response_parts = []

        main_response = ""
        for r in results:
            if r.response and len(r.response) > len(main_response):
                main_response = r.response

        if main_response:
            response_parts.append(main_response)

        if issues:
            high_count = sum(1 for i in issues if (i.get("severity") or "").lower() == "high")
            medium_count = sum(1 for i in issues if (i.get("severity") or "").lower() == "medium")
            summary = f"\n\n📊 审计问题汇总：共发现 {len(issues)} 个问题"
            if high_count > 0:
                summary += f"，🔴 高风险 {high_count} 个"
            if medium_count > 0:
                summary += f"，🟡 中风险 {medium_count} 个"
            response_parts.append(summary)

        perspective_names = {
            "shixian": "时现（建设项目全流程）视角",
            "yinping": "尹平（免疫系统/国家治理）视角",
            "zhengshiqiao": "郑石桥（整改闭环/责任认定）视角",
            "chen_yiwei": "陈奕蔚（会计准则）视角",
            "advisory_board": "专家顾问团综合评审",
        }
        if expert_perspective and expert_perspective in perspective_names:
            response_parts.append(f"\n👤 已采用{perspective_names[expert_perspective]}进行分析")

        if enhancements:
            enhance_names = ", ".join(e.get("skill_id", "") for e in enhancements[:3])
            if enhance_names:
                response_parts.append(f"\n🔧 已自动协同技能: {enhance_names}")

        skills_used = set()
        for r in results:
            skills_used.update(r.skills_used)
        if skills_used and context and len(skills_used) > 1:
            response_parts.append(f"\n📋 协同技能: {', '.join(sorted(skills_used))}")

        return "\n".join(response_parts)
