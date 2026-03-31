import os
import re
from typing import Any, Dict, List

from docx import Document

from app.core.logger import logger


class AuditRegulationImporter:
    """审计法规向导导入器 - 从Word文档导入审计规则"""

    def __init__(self):
        self.base_dir = os.path.dirname(os.path.abspath(__file__)).replace("app\\services", "")
        self.files = {
            "fixed_assets": "审计常用定性表述及适用法规向导--固定资产投资审计2020.docx",
            "resource_env": "审计常用定性表述及适用法规向导--资源环境审计2020.docx",
            "budget_execution": "审计常用定性表述及适用法规向导--中央部门预算执行审计2020.docx",
            "rural_village": "审计常用定性表述及适用法规向导--乡村振兴相关政策和资金审计2020.docx",
            "social_security": "审计常用定性表述及适用法规向导--社保资金审计2020.docx",
            "education_culture": "审计常用定性表述及适用法规向导--教科文卫审计2020.docx",
            "foreign_aid": "审计常用定性表述及适用法规向导--国外贷援款项目审计2020.docx",
            "fiscal_debt": "审计常用定性表述及适用法规向导--财政预决算及债务审计2020.docx",
        }

    def import_all_regulations(self) -> List[Dict]:
        """导入所有审计法规向导"""
        all_rules = []

        for key, filename in self.files.items():
            filepath = os.path.join(self.base_dir, filename)
            if os.path.exists(filepath):
                try:
                    rules = self.import_regulation_file(filepath, key)
                    if rules:
                        all_rules.extend(rules)
                        logger.info(f"成功导入: {filename}, 规则数: {len(rules)}")
                    else:
                        logger.warning(f"未提取到规则: {filename}")
                except Exception as e:
                    logger.error(f"导入失败 {filename}: {str(e)}")

        logger.info(f"总共导入 {len(all_rules)} 条规则")
        return all_rules

    def import_regulation_file(self, filepath: str, category: str) -> List[Dict]:
        """导入单个法规向导文件"""
        try:
            doc = Document(filepath)
        except Exception as e:
            logger.error(f"无法读取文件 {filepath}: {e}")
            return []

        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

        rules = []
        current_section = ""
        rule_id = 1

        i = 0
        while i < len(paragraphs):
            line = paragraphs[i]

            # 匹配章节标题
            if (
                re.match(
                    r"^[一二三四五六七八九十]+[、\s]+[【\[]*\s*[a-zA-Z0-9\u4e00-\u9fa5]+", line
                )
                and len(line) < 40
            ):
                if "方面" in line or "问题" in line:
                    current_section = line.strip()
                    i += 1
                    continue

            # 匹配规则标题 ◆1.1 或 ◆1.1.1 或 1.1
            title_match = re.match(r"^[◆\s]*(\d+\.?\d*)[.\s　]+(.+)$", line)
            if title_match:
                rule_num = title_match.group(1)
                rule_title = title_match.group(2).strip()

                # 清理标题
                rule_title = re.sub(r"\s*[-–]\s*\d+\s*$", "", rule_title)
                rule_title = re.sub(r"^\d+\s+", "", rule_title)

                if len(rule_title) < 2:
                    i += 1
                    continue

                manifestation = ""
                regulation_basis = []
                punishment_basis = ""

                # 收集相关内容
                j = i + 1
                while j < len(paragraphs):
                    next_line = paragraphs[j]

                    # 遇到下一个规则标题则停止
                    if re.match(r"^[◆\s]*\d+\.?\d*[.\s]", next_line) and len(next_line) < 50:
                        if "◆" in next_line or (
                            re.match(r"^[◆\s]*\d+\.", next_line) and not next_line.startswith("【")
                        ):
                            break

                    if "【常见表现形式】" in next_line:
                        manifest_text = (
                            next_line.replace("【常见表现形式】", "")
                            .replace("【", "")
                            .replace("】", "")
                            .strip()
                        )
                        if manifest_text:
                            manifestation = manifest_text
                        # 继续收集后续行
                        k = j + 1
                        while k < len(paragraphs):
                            if "【" in paragraphs[k]:
                                break
                            if paragraphs[k].strip():
                                manifestation += " " + paragraphs[k].strip()
                            k += 1
                        j = k

                    elif "【定性依据】" in next_line or "【定性 依据】" in next_line:
                        reg_text = (
                            next_line.replace("【定性依据】", "")
                            .replace("【定性 依据】", "")
                            .replace("【", "")
                            .replace("】", "")
                            .strip()
                        )
                        if reg_text:
                            regulation_basis.append(reg_text)
                        k = j + 1
                        while k < len(paragraphs):
                            if "【" in paragraphs[k]:
                                break
                            text = paragraphs[k].strip()
                            if text:
                                if regulation_basis:
                                    regulation_basis[-1] += " " + text
                                else:
                                    regulation_basis.append(text)
                            k += 1
                        j = k

                    elif "【处理处罚依据】" in next_line or "【处理 处罚依据】" in next_line:
                        pun_text = (
                            next_line.replace("【处理处罚依据】", "")
                            .replace("【处理 处罚依据】", "")
                            .replace("【", "")
                            .replace("】", "")
                            .strip()
                        )
                        if pun_text:
                            punishment_basis = pun_text
                        k = j + 1
                        while k < len(paragraphs):
                            if "【" in paragraphs[k]:
                                break
                            if paragraphs[k].strip():
                                punishment_basis += " " + paragraphs[k].strip()
                            k += 1
                        j = k

                    j += 1

                if not manifestation:
                    manifestation = rule_title

                keywords = self._extract_keywords(rule_title, manifestation)
                severity = self._determine_severity(manifestation)

                rule = {
                    "id": f"{category.upper()}_{rule_id:04d}",
                    "category": category,
                    "sub_category": current_section[:100] if current_section else "",
                    "name": rule_title[:150],
                    "keywords": keywords,
                    "description": manifestation[:800],
                    "severity": severity,
                    "regulation_basis": (
                        [r[:500] for r in regulation_basis[:5]] if regulation_basis else []
                    ),
                    "handling": punishment_basis[:500] if punishment_basis else "",
                }
                rules.append(rule)
                rule_id += 1

            i += 1

        return rules

    def _extract_keywords(self, title: str, manifestation: str) -> List[str]:
        """提取关键词"""
        text = title + " " + manifestation
        keywords = []

        keyword_patterns = [
            "违规",
            "违法",
            "违反",
            "未按规定",
            "未按照",
            "擅自",
            "虚假",
            "套取",
            "截留",
            "挪用",
            "侵占",
            "骗取",
            "超标",
            "超标准",
            "未经批准",
            "未履行",
            "未执行",
            "未落实",
            "不按照",
            "不符合",
            "化整为零",
            "规避",
            "串通",
            "围标",
            "转包",
            "违法分包",
            "虚列",
            "滞留",
            "隐瞒",
            "坐支",
            "私设",
            "小金库",
            "越权",
            "降低标准",
            "变更",
            "出租",
            "出借",
            "转让",
            "少缴",
            "缓缴",
            "减免",
            "挤占",
            "占用",
            "审批",
        ]

        for kw in keyword_patterns:
            if kw in text and kw not in keywords:
                keywords.append(kw)

        return keywords[:15]

    def _determine_severity(self, manifestation: str) -> str:
        """判断严重程度"""
        high_severity = [
            "重大",
            "套取",
            "骗取",
            "挪用",
            "侵占",
            "串通",
            "围标",
            "转包",
            "违法分包",
            "私设",
            "小金库",
            "违规举债",
            "隐性债务",
            "骗取社保",
            "套取惠农",
            "严重",
            "犯罪",
        ]

        for kw in high_severity:
            if kw in manifestation:
                return "重大"

        medium_severity = [
            "重要",
            "违规",
            "违反",
            "超标准",
            "未经批准",
            "未按规定",
            "未按照",
            "擅自",
            "不规范",
            "不到位",
            "未落实",
            "越权",
        ]

        for kw in medium_severity:
            if kw in manifestation:
                return "重要"

        return "一般"


audit_regulation_importer = AuditRegulationImporter()
