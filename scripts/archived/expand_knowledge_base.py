#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Expand knowledge base script
"""

import json
import os
import sys
from loguru import logger

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.knowledge_base import knowledge_base


def load_existing_knowledge() -> dict:
    """Load existing knowledge from JSON file"""
    data_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "data", "knowledge_index.json")
    if os.path.exists(data_path):
        try:
            with open(data_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load existing knowledge: {e}")
            return {}
    return {}


def save_knowledge(data: dict):
    """Save knowledge to JSON file"""
    data_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "data", "knowledge_index.json")
    try:
        with open(data_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"Knowledge saved to {data_path}")
    except Exception as e:
        logger.error(f"Failed to save knowledge: {e}")


def add_regulation(data: dict, title: str, content: str, category: str = "法律", key_points: list = None):
    """Add a regulation to knowledge base"""
    if "audit_regulations" not in data:
        data["audit_regulations"] = []
    
    # Generate unique ID
    import uuid
    regulation_id = str(uuid.uuid4())
    
    regulation = {
        "id": regulation_id,
        "name": title,
        "content": content,
        "category": category,
        "key_points": key_points or []
    }
    
    data["audit_regulations"].append(regulation)
    logger.info(f"Added regulation: {title}")
    return regulation_id


def add_issue(data: dict, category: str, description: str, severity: str = "重要", keywords: list = None):
    """Add an issue to knowledge base"""
    if "audit_issues" not in data:
        data["audit_issues"] = []
    
    # Generate unique ID
    import uuid
    issue_id = str(uuid.uuid4())
    
    issue = {
        "id": issue_id,
        "category": category,
        "description": description,
        "severity": severity,
        "keywords": keywords or []
    }
    
    data["audit_issues"].append(issue)
    logger.info(f"Added issue: {category}")
    return issue_id


def add_case(data: dict, title: str, summary: str, category: str = "财务违规", case_type: str = "典型案例"):
    """Add a case to knowledge base"""
    if "audit_cases" not in data:
        data["audit_cases"] = []
    
    # Generate unique ID
    import uuid
    case_id = str(uuid.uuid4())
    
    case = {
        "id": case_id,
        "title": title,
        "summary": summary,
        "category": category,
        "case_type": case_type
    }
    
    data["audit_cases"].append(case)
    logger.info(f"Added case: {title}")
    return case_id


def main():
    """Main function"""
    try:
        # Load existing knowledge
        knowledge_data = load_existing_knowledge()
        
        # Add new regulations
        logger.info("Adding new regulations...")
        add_regulation(
            knowledge_data,
            "中华人民共和国审计法",
            "为了加强国家的审计监督，维护国家财政经济秩序，提高财政资金使用效益，促进廉政建设，保障国民经济健康发展，根据宪法，制定本法。",
            "法律",
            ["审计监督", "财政经济秩序", "廉政建设"]
        )
        
        add_regulation(
            knowledge_data,
            "中华人民共和国预算法",
            "为了规范政府收支行为，强化预算约束，加强对预算的管理和监督，建立健全全面规范、公开透明的预算制度，保障经济社会的健康发展，根据宪法，制定本法。",
            "法律",
            ["预算管理", "政府收支", "预算监督"]
        )
        
        # Add new issues
        logger.info("Adding new issues...")
        add_issue(
            knowledge_data,
            "财务违规",
            "虚增收入，通过伪造交易、提前确认收入等方式虚增企业收入，粉饰财务报表。",
            "重大",
            ["虚增收入", "财务造假", "报表粉饰"]
        )
        
        add_issue(
            knowledge_data,
            "预算管理",
            "预算编制不科学，缺乏合理性和可行性，导致预算执行偏差较大。",
            "重要",
            ["预算编制", "预算执行", "预算偏差"]
        )
        
        # Add new cases
        logger.info("Adding new cases...")
        add_case(
            knowledge_data,
            "某企业财务造假案",
            "某上市公司通过虚构交易、伪造银行单据等方式虚增收入和利润，最终被审计机关查处，相关责任人受到法律制裁。",
            "财务违规",
            "典型案例"
        )
        
        add_case(
            knowledge_data,
            "某政府部门预算违规案",
            "某政府部门在预算执行过程中，超预算支出，挪用专项资金，被审计机关发现并责令整改。",
            "预算管理",
            "行业案例"
        )
        
        # Save knowledge
        save_knowledge(knowledge_data)
        
        # Get statistics
        total_regulations = len(knowledge_data.get("audit_regulations", []))
        total_issues = len(knowledge_data.get("audit_issues", []))
        total_cases = len(knowledge_data.get("audit_cases", []))
        total_items = total_regulations + total_issues + total_cases
        
        logger.success(f"Knowledge base expanded successfully!")
        logger.info(f"Knowledge base statistics:")
        logger.info(f"- Total items: {total_items}")
        logger.info(f"- Regulations: {total_regulations}")
        logger.info(f"- Issues: {total_issues}")
        logger.info(f"- Cases: {total_cases}")
        
        # Test search
        test_query = "财务违规"
        results = knowledge_base.search(test_query)
        logger.info(f"Search results for '{test_query}': {len(results)} items found")
        
    except Exception as e:
        logger.error(f"Error expanding knowledge base: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()