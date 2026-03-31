from typing import List, Dict, Any

def rerank_results(results: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    """重新排序搜索结果"""
    # 简单的基于关键词匹配的排序
    def score(result):
        score = 0
        if query.lower() in result.get("title", "").lower():
            score += 5
        if query.lower() in result.get("content", "").lower():
            score += 3
        return score
    
    return sorted(results, key=score, reverse=True)

def search_in_text(text: str, query: str) -> List[Dict[str, Any]]:
    """在文本中搜索关键词"""
    import re
    matches = []
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    for match in pattern.finditer(text):
        matches.append({
            "text": match.group(0),
            "start": match.start(),
            "end": match.end(),
            "context": text[max(0, match.start() - 50) : match.end() + 50]
        })
    return matches