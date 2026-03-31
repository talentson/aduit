import re
import uuid
from typing import List, Optional, Callable
from ..models import Document, Requirement, RequirementCategory


class RequirementExtractor:
    CRITICAL_KEYWORDS = [
        r"必须", r"严禁", r"不得", r"应当", r"拒绝", r"否决",
        r"一票否决", r"强制", r"不满足.*视为.*无效",
        r"重大偏差", r"严重.*不符"
    ]

    CATEGORY_PATTERNS = {
        RequirementCategory.TECHNICAL: [
            r"技术要求", r"技术规格", r"技术方案", r"功能要求",
            r"性能指标", r"技术标准", r"技术参数", r"系统功能",
            r"实施方案", r"施工方案", r"技术措施"
        ],
        RequirementCategory.COMMERCIAL: [
            r"商务条款", r"付款方式", r"付款条件", r"交货期",
            r"交货时间", r"履约保证金", r"违约责任", r"价格条款",
            r"报价要求", r"结算方式", r"合同工期"
        ],
        RequirementCategory.QUALIFICATION: [
            r"资质要求", r"企业资质", r"资质门槛", r"注册资本",
            r"业绩要求", r"资质证书", r"认证要求", r"行业资质",
            r"资质等级", r"营业执照", r"经营范围"
        ],
        RequirementCategory.PERSONNEL: [
            r"人员要求", r"人员配置", r"项目经理", r"技术负责人",
            r"特殊工种", r"人员数量", r"岗位要求", r"人员资质",
            r"建造师", r"工程师", r"技术员"
        ]
    }

    def __init__(self):
        self.critical_patterns = [re.compile(p, re.IGNORECASE) for p in self.CRITICAL_KEYWORDS]
        self.category_patterns = {
            cat: [re.compile(p, re.IGNORECASE) for p in patterns]
            for cat, patterns in self.CATEGORY_PATTERNS.items()
        }

    def extract(
        self,
        document: Document,
        progress_callback: Optional[Callable[[str, int, int], None]] = None
    ) -> List[Requirement]:
        requirements: List[Requirement] = []
        full_text = "\n".join([page.text for page in document.content])

        sections = self._identify_sections(full_text)

        total_sections = len(sections)
        for idx, section in enumerate(sections):
            category = self._classify_section(section)
            section_requirements = self._extract_from_section(section, category)

            for req in section_requirements:
                requirements.append(req)

            if progress_callback:
                progress_callback("招标要求提取中", idx + 1, total_sections)

        return requirements

    def _identify_sections(self, text: str) -> List[dict]:
        sections = []
        lines = text.split('\n')

        current_section = None
        current_content = []

        for line in lines:
            if self._is_section_header(line):
                if current_section and current_content:
                    sections.append({
                        "header": current_section,
                        "content": '\n'.join(current_content)
                    })
                current_section = line.strip()
                current_content = []
            else:
                current_content.append(line)

        if current_section and current_content:
            sections.append({
                "header": current_section,
                "content": '\n'.join(current_content)
            })

        return sections

    def _is_section_header(self, line: str) -> bool:
        header_patterns = [
            r'^第[一二三四五六七八九十\d]+[章节条]',
            r'^\d+[.、]',
            r'^[一二三四五六七八九十]+[.、]',
            r'^(技术要求|商务条款|资质要求|人员配置)',
        ]
        for pattern in header_patterns:
            if re.match(pattern, line.strip()):
                return True
        return False

    def _classify_section(self, section: dict) -> RequirementCategory:
        header = section.get("header", "")
        content = section.get("content", "")
        combined = header + " " + content

        for category, patterns in self.category_patterns.items():
            for pattern in patterns:
                if pattern.search(combined):
                    return category

        return RequirementCategory.TECHNICAL

    def _extract_from_section(
        self,
        section: dict,
        category: RequirementCategory
    ) -> List[Requirement]:
        requirements = []
        content = section["content"]

        requirement_items = self._split_into_items(content)

        for item in requirement_items:
            if self._is_valid_requirement(item):
                req_id = str(uuid.uuid4())[:8]
                is_critical = self._is_critical(item)

                requirement = Requirement(
                    id=req_id,
                    category=category,
                    text=item.strip(),
                    is_critical=is_critical
                )
                requirements.append(requirement)

        return requirements

    def _split_into_items(self, content: str) -> List[str]:
        items = []
        lines = content.split('\n')
        current_item = []

        for line in lines:
            line = line.strip()
            if not line:
                continue

            if re.match(r'^\d+[.、)]', line) or re.match(r'^[a-zA-Z][.、)]', line):
                if current_item:
                    items.append('\n'.join(current_item))
                current_item = [line]
            else:
                current_item.append(line)

        if current_item:
            items.append('\n'.join(current_item))

        return items

    def _is_valid_requirement(self, text: str) -> bool:
        if len(text.strip()) < 10:
            return False

        requirement_indicators = [
            r"应当", r"必须", r"要求", r"需要", r"必须满足",
            r"不低于", r"不超过", r"不少于", r"不多于",
            r"符合", r"达到", r"具备"
        ]

        for indicator in requirement_indicators:
            if re.search(indicator, text):
                return True

        return False

    def _is_critical(self, text: str) -> bool:
        for pattern in self.critical_patterns:
            if pattern.search(text):
                return True
        return False

    def extract_from_plain_text(self, text: str) -> List[Requirement]:
        doc = Document(
            file_path="",
            file_name="plain_text",
            total_pages=1,
            content=[{"page_num": 1, "text": text, "images": []}],
            metadata={}
        )
        return self.extract(doc)