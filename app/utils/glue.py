"""
Glue Programming Utilities

This module provides common utilities and functions that can be reused across the project,
following the Glue Programming approach from Vibe Coding Guide.
"""

import hashlib
from app.core.logger import logger
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

# logger migrated to app.core.logger
def extract_text_from_data(data: Dict[str, Any]) -> str:
    """
    Extract all text from parsed data

    Args:
        data: Parsed data dictionary

    Returns:
        Extracted text as a single string
    """
    texts = []

    # Extract from documents
    for doc in data.get("documents", []):
        if isinstance(doc, dict):
            texts.append(doc.get("text", ""))
        else:
            texts.append(str(doc))

    # Extract from texts
    for txt in data.get("texts", []):
        if isinstance(txt, dict):
            texts.append(txt.get("text", ""))
        else:
            texts.append(str(txt))

    # Extract from tables
    for table in data.get("tables", []):
        if isinstance(table, dict) and "data" in table:
            for row in table["data"]:
                if isinstance(row, dict):
                    texts.extend(str(v) for v in row.values() if v)
                else:
                    texts.append(str(row))

    return "\n".join(filter(None, texts))


def extract_document_refs(data: Dict[str, Any]) -> List[str]:
    """
    Extract document references from parsed data

    Args:
        data: Parsed data dictionary

    Returns:
        List of document filenames
    """
    refs = []

    # Extract from documents
    for doc in data.get("documents", []):
        if isinstance(doc, dict) and "file_path" in doc:
            refs.append(Path(doc["file_path"]).name)

    # Extract from texts
    for txt in data.get("texts", []):
        if isinstance(txt, dict) and "file_path" in txt:
            refs.append(Path(txt["file_path"]).name)

    return list(set(refs))


def extract_amounts(text: str) -> List[float]:
    """
    Extract amounts from text

    Args:
        text: Text to extract amounts from

    Returns:
        List of extracted amounts
    """
    amounts = []

    # Match common amount formats
    amount_patterns = [
        r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:万元|亿元|元)",
        r"[￥$]\s*(\d+(?:,\d{3})*(?:\.\d+)?)",
        r"金额[为是]\s*(\d+(?:,\d{3})*(?:\.\d+)?)",
    ]

    for pattern in amount_patterns:
        matches = re.findall(pattern, text)
        for match_str in matches:
            try:
                # Clean and convert to float
                clean_num = float(match_str.replace(",", ""))
                amounts.append(clean_num)
            except ValueError:
                continue

    return amounts


def extract_locations(text: str) -> List[str]:
    """
    Extract location information from text

    Args:
        text: Text to extract locations from

    Returns:
        List of extracted locations
    """
    # Extract common location patterns
    location_pattern = r"(?:省|市|县|区|镇|村)[\u4e00-\u9fa5]{1,5}"
    matches = re.findall(location_pattern, text)
    locations = list(set(matches))[:5]  # Deduplicate and limit

    return locations


def calculate_text_similarity(text1: str, text2: str) -> float:
    """
    Calculate similarity between two texts

    Args:
        text1: First text
        text2: Second text

    Returns:
        Similarity score (0-1)
    """
    words1 = set(text1.lower().split())
    words2 = set(text2.lower().split())

    if not words1 and not words2:
        return 1.0
    if not words1 or not words2:
        return 0.0

    intersection = len(words1.intersection(words2))
    union = len(words1.union(words2))
    return intersection / union if union > 0 else 0.0


def generate_unique_id(prefix: str, content: str) -> str:
    """
    Generate a unique ID based on content

    Args:
        prefix: ID prefix
        content: Content to generate ID from

    Returns:
        Unique ID
    """
    content_hash = hashlib.md5(content.encode()).hexdigest()[:8]
    return f"{prefix}_{content_hash}"


def extract_context(text: str, matched_text: str, window_size: int) -> str:
    """
    Extract context around matched text

    Args:
        text: Full text
        matched_text: Matched text
        window_size: Context window size

    Returns:
        Extracted context
    """
    pos = text.find(matched_text)
    if pos == -1:
        return ""

    start = max(0, pos - window_size // 2)
    end = min(len(text), pos + len(matched_text) + window_size // 2)
    return text[start:end].strip()


def evaluate_context_quality(context: str) -> float:
    """
    Evaluate context quality

    Args:
        context: Context text

    Returns:
        Quality score (0-1)
    """
    if not context:
        return 0.5

    score = 1.0

    # Penalize short context
    if len(context) < 50:
        score *= 0.7

    # Reward context with complete sentences
    if context.count("。") >= 1 or context.count(".") >= 1:
        score *= 1.2

    # Penalize context with only numbers or symbols
    if re.match(r"^[\d\s\-\+\.\,]+$", context.strip()):
        score *= 0.5

    return min(score, 1.0)


def build_keyword_index(keywords: List[str]) -> Dict[str, List[int]]:
    """
    Build keyword index for efficient matching

    Args:
        keywords: List of keywords

    Returns:
        Keyword index mapping
    """
    index = defaultdict(list)
    for i, keyword in enumerate(keywords):
        index[keyword.lower()].append(i)
    return index


def compile_patterns(patterns: List[str]) -> Dict[str, re.Pattern]:
    """
    Compile regular expression patterns

    Args:
        patterns: List of regex patterns

    Returns:
        Compiled patterns
    """
    compiled = {}
    for pattern in patterns:
        try:
            compiled[pattern] = re.compile(pattern, re.IGNORECASE)
        except re.error as e:
            logger.warning(f"Regex compilation failed for pattern {pattern}: {e}")
    return compiled


def filter_by_confidence(items: List[Any], confidence_field: str, threshold: float) -> List[Any]:
    """
    Filter items by confidence score

    Args:
        items: List of items
        confidence_field: Field name containing confidence score
        threshold: Confidence threshold

    Returns:
        Filtered items
    """
    return [item for item in items if getattr(item, confidence_field, 0) >= threshold]


def limit_by_category(items: List[Any], category_field: str, max_per_category: int) -> List[Any]:
    """
    Limit items per category

    Args:
        items: List of items
        category_field: Field name containing category
        max_per_category: Maximum items per category

    Returns:
        Limited items
    """
    limited = []
    category_count = defaultdict(int)

    for item in items:
        category = getattr(item, category_field, "")
        if category_count[category] < max_per_category:
            limited.append(item)
            category_count[category] += 1

    return limited


def sort_by_severity(
    items: List[Any], severity_field: str, severity_order: Dict[str, int]
) -> List[Any]:
    """
    Sort items by severity

    Args:
        items: List of items
        severity_field: Field name containing severity
        severity_order: Severity order mapping

    Returns:
        Sorted items
    """
    return sorted(items, key=lambda x: -severity_order.get(getattr(x, severity_field, ""), 0))


def safe_execute(func, *args, **kwargs) -> Any:
    """
    Safely execute a function with error handling

    Args:
        func: Function to execute
        *args: Positional arguments
        **kwargs: Keyword arguments

    Returns:
        Function result or None if error occurs
    """
    try:
        return func(*args, **kwargs)
    except Exception as e:
        logger.error(f"Error executing function {func.__name__}: {e}")
        return None


def merge_dicts(dict1: Dict, dict2: Dict) -> Dict:
    """
    Merge two dictionaries

    Args:
        dict1: First dictionary
        dict2: Second dictionary

    Returns:
        Merged dictionary
    """
    merged = dict1.copy()
    for key, value in dict2.items():
        if key in merged:
            if isinstance(merged[key], list) and isinstance(value, list):
                merged[key].extend(value)
            elif isinstance(merged[key], dict) and isinstance(value, dict):
                merged[key] = merge_dicts(merged[key], value)
            else:
                merged[key] = value
        else:
            merged[key] = value
    return merged


def validate_input(data: Dict, required_fields: List[str]) -> Tuple[bool, List[str]]:
    """
    Validate input data

    Args:
        data: Input data
        required_fields: List of required fields

    Returns:
        (is_valid, missing_fields)
    """
    missing = []
    for field in required_fields:
        if field not in data or not data[field]:
            missing.append(field)
    return len(missing) == 0, missing


def sanitize_string(text: str) -> str:
    """
    Sanitize string for safe use

    Args:
        text: Input text

    Returns:
        Sanitized text
    """
    # Remove control characters
    sanitized = re.sub(r"[\x00-\x1f\x7f]", "", text)
    # Remove excessive whitespace
    sanitized = re.sub(r"\s+", " ", sanitized).strip()
    return sanitized


def format_response(success: bool, data: Any = None, error: str = None) -> Dict:
    """
    Format API response

    Args:
        success: Whether the operation was successful
        data: Response data
        error: Error message if applicable

    Returns:
        Formatted response
    """
    response = {"success": success}
    if data is not None:
        response["data"] = data
    if error:
        response["error"] = error
    return response
