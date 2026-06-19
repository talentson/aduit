"""Tests for Audit Sampling Module - MT-2."""
from __future__ import annotations

import pytest

from app.services.sampling import (
    AVAILABLE_METHODS,
    SamplingEngine,
    SamplingResult,
    build_sampling_engine,
)


class TestSamplingEngine:
    """抽样引擎测试。"""

    def test_build_engine(self):
        """测试构建引擎。"""
        engine = build_sampling_engine(seed=42)
        assert isinstance(engine, SamplingEngine)

    def test_random_sample_basic(self):
        """测试随机抽样基本功能。"""
        engine = SamplingEngine(seed=42)
        population = list(range(100))
        result = engine.random_sample(population, sample_size=10)

        assert isinstance(result, SamplingResult)
        assert result.method == "random"
        assert result.sample_size == 10
        assert result.population_size == 100
        assert result.confidence_level == 0.95
        assert len(result.items) == 10
        assert all(item in population for item in result.items)

    def test_random_sample_with_confidence(self):
        """测试不同置信水平的随机抽样。"""
        engine = SamplingEngine(seed=42)
        population = list(range(50))
        result = engine.random_sample(population, sample_size=5, confidence_level=0.99)

        assert result.confidence_level == 0.99
        assert len(result.items) == 5

    def test_random_sample_empty_population(self):
        """测试空总体。"""
        engine = SamplingEngine(seed=42)
        with pytest.raises(ValueError, match="总体不能为空"):
            engine.random_sample([], sample_size=5)

    def test_random_sample_invalid_size(self):
        """测试无效样本量。"""
        engine = SamplingEngine(seed=42)
        population = list(range(10))

        with pytest.raises(ValueError, match="样本量必须大于 0"):
            engine.random_sample(population, sample_size=0)

        with pytest.raises(ValueError, match="样本量不能大于总体数量"):
            engine.random_sample(population, sample_size=20)

    def test_random_sample_invalid_confidence(self):
        """测试无效置信水平。"""
        engine = SamplingEngine(seed=42)
        population = list(range(10))

        with pytest.raises(ValueError, match="置信水平必须在"):
            engine.random_sample(population, sample_size=5, confidence_level=0)

        with pytest.raises(ValueError, match="置信水平必须在"):
            engine.random_sample(population, sample_size=5, confidence_level=1.5)

    def test_stratified_sample_basic(self):
        """测试分层抽样基本功能。"""
        engine = SamplingEngine(seed=42)
        population = [
            {"id": i, "category": "A" if i < 30 else "B"}
            for i in range(50)
        ]
        result = engine.stratified_sample(
            population,
            strata_field="category",
            sample_size=10,
        )

        assert isinstance(result, SamplingResult)
        assert result.method == "stratified"
        assert result.sample_size == 10
        assert result.population_size == 50
        assert "strata" in result.metadata
        assert "num_strata" in result.metadata
        assert result.metadata["num_strata"] == 2

    def test_stratified_sample_proportional(self):
        """测试分层抽样按比例分配。"""
        engine = SamplingEngine(seed=42)
        population = [
            {"id": i, "type": "X" if i < 20 else "Y"}
            for i in range(100)
        ]
        result = engine.stratified_sample(
            population,
            strata_field="type",
            sample_size=20,
        )

        # 应该按比例抽取
        x_count = sum(1 for item in result.items if item["type"] == "X")
        y_count = sum(1 for item in result.items if item["type"] == "Y")
        assert x_count > 0
        assert y_count > 0
        assert len(result.items) == 20

    def test_stratified_sample_missing_field(self):
        """测试缺少分层字段。"""
        engine = SamplingEngine(seed=42)
        population = [{"id": 1}, {"id": 2}]

        with pytest.raises(ValueError, match="元素缺少分层字段"):
            engine.stratified_sample(population, strata_field="category", sample_size=1)

    def test_stratified_sample_not_dict(self):
        """测试非字典元素。"""
        engine = SamplingEngine(seed=42)
        population = [1, 2, 3]

        with pytest.raises(ValueError, match="分层抽样要求总体元素为字典"):
            engine.stratified_sample(population, strata_field="category", sample_size=1)

    def test_monetary_unit_sample_basic(self):
        """测试货币单元抽样基本功能。"""
        engine = SamplingEngine(seed=42)
        items = [f"item_{i}" for i in range(50)]
        values = [100.0 * (i + 1) for i in range(50)]

        result = engine.monetary_unit_sample(
            items=items,
            values=values,
            sample_size=10,
        )

        assert isinstance(result, SamplingResult)
        assert result.method == "monetary_unit"
        assert result.sample_size >= 1
        assert result.population_size == 50
        assert "total_value" in result.metadata
        assert "sampling_interval" in result.metadata
        assert "sampled_value_total" in result.metadata
        assert "coverage_ratio" in result.metadata

    def test_monetary_unit_sample_high_value_bias(self):
        """测试货币单元抽样偏向高价值项目。"""
        engine = SamplingEngine(seed=42)
        items = [f"item_{i}" for i in range(100)]
        # 前 10 个项目价值很高,后 90 个价值很低
        values = [10000.0] * 10 + [100.0] * 90

        result = engine.monetary_unit_sample(
            items=items,
            values=values,
            sample_size=20,
        )

        # 高价值项目应该更可能被抽中
        high_value_indices = {int(item.split("_")[1]) for item in result.items if int(item.split("_")[1]) < 10}
        assert len(high_value_indices) > 0

    def test_monetary_unit_sample_length_mismatch(self):
        """测试项目和金额长度不一致。"""
        engine = SamplingEngine(seed=42)
        items = ["a", "b", "c"]
        values = [100.0, 200.0]

        with pytest.raises(ValueError, match="项目列表与金额列表长度不一致"):
            engine.monetary_unit_sample(items=items, values=values, sample_size=2)

    def test_monetary_unit_sample_zero_total(self):
        """测试总金额为 0。"""
        engine = SamplingEngine(seed=42)
        items = ["a", "b"]
        values = [0.0, 0.0]

        with pytest.raises(ValueError, match="总金额必须大于 0"):
            engine.monetary_unit_sample(items=items, values=values, sample_size=1)

    def test_systematic_sample_basic(self):
        """测试系统抽样基本功能。"""
        engine = SamplingEngine(seed=42)
        population = list(range(100))
        result = engine.systematic_sample(population, interval=10)

        assert isinstance(result, SamplingResult)
        assert result.method == "systematic"
        assert result.population_size == 100
        assert "interval" in result.metadata
        assert "start" in result.metadata
        assert result.metadata["interval"] == 10

        # 验证等距抽样
        if len(result.items) > 1:
            diffs = [result.items[i+1] - result.items[i] for i in range(len(result.items)-1)]
            assert all(d == 10 for d in diffs)

    def test_systematic_sample_different_intervals(self):
        """测试不同间隔的系统抽样。"""
        engine = SamplingEngine(seed=42)
        population = list(range(50))

        result1 = engine.systematic_sample(population, interval=5)
        result2 = engine.systematic_sample(population, interval=10)

        assert len(result1.items) > len(result2.items)

    def test_systematic_sample_invalid_interval(self):
        """测试无效抽样间隔。"""
        engine = SamplingEngine(seed=42)
        population = list(range(10))

        with pytest.raises(ValueError, match="抽样间隔必须大于 0"):
            engine.systematic_sample(population, interval=0)

    def test_sampling_result_to_dict(self):
        """测试 SamplingResult 转字典。"""
        result = SamplingResult(
            method="random",
            sample_size=10,
            population_size=100,
            confidence_level=0.95,
            items=[1, 2, 3],
            metadata={"seed": 42},
        )
        d = result.to_dict()

        assert d["method"] == "random"
        assert d["sample_size"] == 10
        assert d["population_size"] == 100
        assert d["confidence_level"] == 0.95
        assert d["items"] == [1, 2, 3]
        assert d["metadata"] == {"seed": 42}


class TestAvailableMethods:
    """可用方法测试。"""

    def test_available_methods_structure(self):
        """测试可用方法列表结构。"""
        assert isinstance(AVAILABLE_METHODS, list)
        assert len(AVAILABLE_METHODS) == 4

        for method in AVAILABLE_METHODS:
            assert "id" in method
            assert "name" in method
            assert "description" in method
            assert isinstance(method["id"], str)
            assert isinstance(method["name"], str)
            assert isinstance(method["description"], str)

    def test_available_methods_ids(self):
        """测试可用方法 ID。"""
        method_ids = [m["id"] for m in AVAILABLE_METHODS]
        assert "random" in method_ids
        assert "stratified" in method_ids
        assert "monetary_unit" in method_ids
        assert "systematic" in method_ids


class TestSamplingEdgeCases:
    """边界情况测试。"""

    def test_sample_size_equals_population(self):
        """测试样本量等于总体。"""
        engine = SamplingEngine(seed=42)
        population = list(range(10))
        result = engine.random_sample(population, sample_size=10)

        assert len(result.items) == 10
        assert set(result.items) == set(population)

    def test_stratified_single_stratum(self):
        """测试单层分层抽样。"""
        engine = SamplingEngine(seed=42)
        population = [{"id": i, "type": "A"} for i in range(20)]
        result = engine.stratified_sample(
            population,
            strata_field="type",
            sample_size=10,
        )

        assert len(result.items) == 10
        assert result.metadata["num_strata"] == 1

    def test_monetary_unit_single_item(self):
        """测试单个项目的货币单元抽样。"""
        engine = SamplingEngine(seed=42)
        items = ["only_one"]
        values = [1000.0]

        result = engine.monetary_unit_sample(
            items=items,
            values=values,
            sample_size=1,
        )

        assert len(result.items) == 1
        assert result.items[0] == "only_one"

    def test_systematic_interval_larger_than_population(self):
        """测试间隔大于总体。"""
        engine = SamplingEngine(seed=42)
        population = list(range(5))
        result = engine.systematic_sample(population, interval=10)

        # 应该只抽到 1 个或 0 个
        assert len(result.items) <= 1


class TestSamplingReproducibility:
    """可重复性测试。"""

    def test_random_sample_reproducible_with_seed(self):
        """测试相同种子的随机抽样结果一致。"""
        population = list(range(100))

        engine1 = SamplingEngine(seed=42)
        result1 = engine1.random_sample(population, sample_size=10)

        engine2 = SamplingEngine(seed=42)
        result2 = engine2.random_sample(population, sample_size=10)

        assert result1.items == result2.items

    def test_stratified_sample_reproducible_with_seed(self):
        """测试相同种子的分层抽样结果一致。"""
        population = [{"id": i, "cat": "A" if i < 50 else "B"} for i in range(100)]

        engine1 = SamplingEngine(seed=42)
        result1 = engine1.stratified_sample(population, "cat", sample_size=20)

        engine2 = SamplingEngine(seed=42)
        result2 = engine2.stratified_sample(population, "cat", sample_size=20)

        assert result1.items == result2.items

    def test_systematic_sample_reproducible_with_seed(self):
        """测试相同种子的系统抽样结果一致。"""
        population = list(range(100))

        engine1 = SamplingEngine(seed=42)
        result1 = engine1.systematic_sample(population, interval=10)

        engine2 = SamplingEngine(seed=42)
        result2 = engine2.systematic_sample(population, interval=10)

        assert result1.items == result2.items
