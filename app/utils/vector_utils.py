import numpy as np
from typing import List, Dict, Any

def calculate_cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """计算余弦相似度"""
    vec1 = np.array(vec1)
    vec2 = np.array(vec2)
    return np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2))

def normalize_vector(vec: List[float]) -> List[float]:
    """归一化向量"""
    vec = np.array(vec)
    norm = np.linalg.norm(vec)
    if norm == 0:
        return vec.tolist()
    return (vec / norm).tolist()

def average_vectors(vectors: List[List[float]]) -> List[float]:
    """计算向量的平均值"""
    return np.mean(vectors, axis=0).tolist()