"""Tests for Knowledge RAG modules - Batch 4 (Round 40)."""
from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

import pytest

from app.knowledge.chunker import (
    Chunk,
    fixed_size_chunks,
    paragraph_chunks,
    recursive_chunks,
    sentence_chunks,
    sliding_window_chunks,
)
from app.knowledge.embedder import CachedEmbedder, cosine_similarity
from app.knowledge.loader import (
    LoadedItem,
    load_json,
    load_kb,
    load_markdown,
    load_markdown_dir,
    loaded_to_chunks,
)
from app.knowledge.ranker import BM25, HybridRanker, RankedResult
from app.knowledge.reranker import (
    CrossEncoderReranker,
    KeywordCoverageScorer,
    RerankedResult,
)
from app.knowledge.retriever import Corpus, HybridRetriever, RetrievalResult
from app.knowledge.synthesizer import SynthContext, build_prompt, synthesize
from app.knowledge.tokenizer import (
    Tokenizer,
    chinese_tokenize,
    default_tokenizer,
    get_stopwords,
    is_chinese_char,
    remove_stopwords,
)


# ─── Tokenizer ───
class TestTokenizer:
    def test_chinese_tokenize_basic(self):
        tokens = chinese_tokenize("审计机关对本级预算执行情况进行审计监督")
        assert any("审计" in t for t in tokens)
        assert any("预算" in t for t in tokens)

    def test_chinese_tokenize_empty(self):
        assert chinese_tokenize("") == []
        assert chinese_tokenize(None) == []  # type: ignore

    def test_chinese_tokenize_min_length(self):
        # min_length=3 means tokens shorter than 3 chars are filtered
        tokens = chinese_tokenize("审计法", min_length=3)
        assert "审计法" in tokens  # 3-char token is kept
        # min_length=4 should filter 3-char
        tokens2 = chinese_tokenize("审计法", min_length=4)
        assert "审计法" not in tokens2

    def test_chinese_tokenize_remove_stop(self):
        tokens_with = chinese_tokenize("这是一个测试", remove_stop=True)
        tokens_without = chinese_tokenize("这是一个测试", remove_stop=False)
        assert len(tokens_with) <= len(tokens_without)

    def test_english_tokenize(self):
        tokens = chinese_tokenize("audit law and regulation")
        assert "audit" in tokens
        assert "law" in tokens

    def test_is_chinese_char(self):
        assert is_chinese_char("中")
        assert is_chinese_char("文")
        assert not is_chinese_char("a")
        assert not is_chinese_char("1")

    def test_get_stopwords(self):
        sw = get_stopwords()
        assert "的" in sw
        assert "the" in sw

    def test_remove_stopwords(self):
        result = remove_stopwords(["审计", "的", "法", "the"])
        assert "审计" in result
        assert "法" in result
        assert "的" not in result
        assert "the" not in result

    def test_tokenizer_class(self):
        t = Tokenizer(min_length=2, remove_stop=True)
        tokens = t("审计监督")
        assert isinstance(tokens, list)

    def test_default_tokenizer(self):
        tokens = default_tokenizer("审计法")
        assert isinstance(tokens, list)


# ─── Chunker ───
class TestChunker:
    def test_fixed_size_chunks(self):
        # 使用 | 分隔让分块生效
        text = "|".join(["a" * 200] * 10)  # 总长 ~2010
        chunks = fixed_size_chunks(text, chunk_size=500, overlap=50, separator="|")
        assert len(chunks) >= 3
        assert all(c.length > 0 for c in chunks)
        # index 连续
        for i, c in enumerate(chunks):
            assert c.index == i

    def test_paragraph_chunks(self):
        text = "短段\n\n" + "这是一个长段落 " * 10 + "\n\n" + "另一段 " * 5
        chunks = paragraph_chunks(text, min_length=20)
        assert len(chunks) >= 1
        assert all(c.length > 0 for c in chunks)

    def test_sentence_chunks(self):
        text = "第一句。第二句！第三句？第四句。第五句。" * 3
        chunks = sentence_chunks(text, max_length=20)
        assert len(chunks) >= 2

    def test_sliding_window_chunks(self):
        text = "abcdefghij" * 100
        chunks = sliding_window_chunks(text, window_size=200, step_size=100)
        assert len(chunks) >= 5

    def test_recursive_chunks(self):
        text = "段落1。\n\n段落2。\n\n段落3。" * 10
        chunks = recursive_chunks(text, chunk_size=100, overlap=10)
        assert all(c.length > 0 for c in chunks)
        assert all(isinstance(c, Chunk) for c in chunks)


# ─── Embedder ───
class TestEmbedder:
    @pytest.mark.asyncio
    async def test_cached_embedder(self):
        # 简单 mock embedder
        class MockEmbedder:
            dimension = 4
            def __init__(self):
                self.calls = 0
            async def embed(self, text):
                self.calls += 1
                return [hash(text) % 7 / 7.0] * 4
            async def embed_batch(self, texts):
                return [[hash(t) % 7 / 7.0] * 4 for t in texts]

        base = MockEmbedder()
        ce = CachedEmbedder(base, max_size=10)  # type: ignore
        v1 = await ce.embed("hello")
        v2 = await ce.embed("hello")
        assert v1 == v2
        assert base.calls == 1
        assert ce.stats()["hits"] == 1

    @pytest.mark.asyncio
    async def test_cached_embedder_batch(self):
        class MockEmbedder:
            dimension = 4
            async def embed(self, text):
                return [1.0, 0.0, 0.0, 0.0]
            async def embed_batch(self, texts):
                return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

        ce = CachedEmbedder(MockEmbedder(), max_size=10)  # type: ignore
        vecs = await ce.embed_batch(["a", "b", "a"])
        assert len(vecs) == 3
        assert vecs[0] == vecs[2]

    def test_cosine_similarity(self):
        a = [1.0, 0.0, 0.0]
        b = [1.0, 0.0, 0.0]
        c = [0.0, 1.0, 0.0]
        assert abs(cosine_similarity(a, b) - 1.0) < 1e-6
        assert abs(cosine_similarity(a, c) - 0.0) < 1e-6

    def test_cosine_similarity_zero(self):
        assert cosine_similarity([0, 0], [1, 1]) == 0.0
        assert cosine_similarity([], [1, 1]) == 0.0


# ─── Ranker ───
class TestRanker:
    def test_bm25_basic(self):
        docs = [
            "审计机关对预算执行情况进行审计",
            "招标投标法实施细则",
            "会计法规范会计核算",
            "审计法是审计工作的根本法",
        ]
        bm = BM25()
        bm.fit(docs)
        scores = bm.score_all("审计法")
        assert scores[3] > scores[0]  # "审计法是..." 应高于 "审计机关..."
        assert all(s >= 0 for s in scores)

    def test_bm25_empty_query(self):
        bm = BM25()
        bm.fit(["a", "b"])
        assert bm.score_all("") == [0.0, 0.0]

    def test_hybrid_ranker(self):
        docs = ["审计法", "招标投标法", "会计法"]
        vectors = [
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
        ]
        r = HybridRanker(weight_bm25=0.3, weight_vector=0.7)
        r.fit(docs, vectors)
        results = r.rank("审计", query_vector=[1.0, 0.0, 0.0], top_k=3)
        assert results[0].index == 0
        assert results[0].score > 0

    def test_hybrid_ranker_no_vector(self):
        docs = ["审计法", "招标投标法", "会计法"]
        r = HybridRanker(weight_bm25=1.0, weight_vector=0.0)
        r.fit(docs)
        results = r.rank("审计", top_k=3)
        assert all(isinstance(x, RankedResult) for x in results)


# ─── Retriever ───
class TestRetriever:
    @pytest.mark.asyncio
    async def test_search_without_embedder(self):
        corpus = Corpus()
        corpus.add(Chunk(text="审计机关对本级预算执行情况进行审计监督", index=0, start=0, end=20))
        corpus.add(Chunk(text="招标投标法实施细则", index=1, start=21, end=35))
        r = HybridRetriever(embedder=None)
        results = await r.search(corpus, "审计监督", top_k=5)
        assert len(results) >= 1
        assert "审计" in results[0].chunk.text

    @pytest.mark.asyncio
    async def test_search_with_embedder(self):
        class MockEmbedder:
            dimension = 4
            async def embed(self, text):
                return [1.0, 0.0, 0.0]
            async def embed_batch(self, texts):
                return [[1.0, 0.0, 0.0] for _ in texts]
        embedder = CachedEmbedder(MockEmbedder())  # type: ignore
        corpus = Corpus()
        corpus.add(Chunk(text="审计法", index=0, start=0, end=3), vector=[1.0, 0.0, 0.0])
        corpus.add(Chunk(text="招标投标法", index=1, start=4, end=10), vector=[0.0, 1.0, 0.0])
        r = HybridRetriever(embedder=embedder)
        results = await r.search(corpus, "审计", top_k=5)
        assert results[0].chunk.text == "审计法"

    @pytest.mark.asyncio
    async def test_search_empty(self):
        r = HybridRetriever()
        results = await r.search(Corpus(), "query")
        assert results == []

    def test_corpus_filter(self):
        corpus = Corpus()
        corpus.add(Chunk(text="a", index=0, start=0, end=1, metadata={"category": "regulation"}))
        corpus.add(Chunk(text="b", index=1, start=2, end=3, metadata={"category": "case"}))
        filtered = corpus.filter(category="regulation")
        assert len(filtered) == 1
        assert filtered.chunks[0].text == "a"


# ─── Reranker ───
class TestReranker:
    @pytest.mark.asyncio
    async def test_keyword_scorer(self):
        s = KeywordCoverageScorer()
        score = await s.score("审计法 法规", "这是一部关于审计法的法规")
        assert 0.0 < score <= 1.0

    @pytest.mark.asyncio
    async def test_reranker(self):
        r1 = RetrievalResult(
            chunk=Chunk(text="审计法是审计工作的根本", index=0, start=0, end=12),
            score=0.5,
        )
        r2 = RetrievalResult(
            chunk=Chunk(text="招标投标相关法规", index=1, start=13, end=22),
            score=0.6,
        )
        reranker = CrossEncoderReranker(weight=0.7)
        results = await reranker.rerank("审计法", [r1, r2])
        assert results[0].result.chunk.text == "审计法是审计工作的根本"
        assert all(isinstance(x, RerankedResult) for x in results)

    @pytest.mark.asyncio
    async def test_reranker_top_k(self):
        results = [
            RetrievalResult(
                chunk=Chunk(text=f"text {i}", index=i, start=i, end=i + 5),
                score=0.5,
            )
            for i in range(10)
        ]
        reranker = CrossEncoderReranker()
        out = await reranker.rerank("text", results, top_k=3)
        assert len(out) == 3


# ─── Loader ───
class TestLoader:
    def test_load_json(self, tmp_path):
        path = tmp_path / "kb.json"
        path.write_text(json.dumps([
            {"title": "审计法", "content": "审计法是...", "category": "regulation"},
            {"title": "案例1", "content": "...", "category": "case"},
        ], ensure_ascii=False), encoding="utf-8")
        items = load_json(path)
        assert len(items) == 2
        assert items[0].title == "审计法"
        assert items[0].category == "regulation"

    def test_load_jsonl(self, tmp_path):
        path = tmp_path / "kb.jsonl"
        path.write_text(
            '{"title": "A", "content": "content a"}\n'
            '{"title": "B", "content": "content b"}\n',
            encoding="utf-8",
        )
        items = load_json(path)
        assert len(items) == 2

    def test_load_markdown_with_frontmatter(self, tmp_path):
        path = tmp_path / "test.md"
        path.write_text(
            "---\n"
            "category: regulation\n"
            "title: 测试文档\n"
            "---\n"
            "# 第一章 总则\n"
            "这是第一章内容。\n"
            "\n"
            "# 第二章 细则\n"
            "这是第二章内容。\n",
            encoding="utf-8",
        )
        items = load_markdown(path)
        assert len(items) == 2
        assert items[0].title == "第一章 总则"

    def test_load_markdown_dir(self, tmp_path):
        (tmp_path / "a.md").write_text("# A\nA 内容", encoding="utf-8")
        (tmp_path / "b.md").write_text("# B\nB 内容", encoding="utf-8")
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "c.md").write_text("# C\nC 内容", encoding="utf-8")
        items = load_markdown_dir(tmp_path, recursive=True)
        assert len(items) == 3

    def test_loaded_to_chunks(self):
        items = [
            LoadedItem(title="T1", content="C1 " * 200, category="reg"),
            LoadedItem(title="T2", content="C2", category="case"),
        ]
        chunks = loaded_to_chunks(items, chunk_size=200, overlap=20)
        assert len(chunks) >= 2
        assert all("category" in c.metadata for c in chunks)

    def test_load_kb_auto(self, tmp_path):
        path = tmp_path / "kb.json"
        path.write_text(json.dumps([{"title": "T", "content": "C"}]), encoding="utf-8")
        items = load_kb(path)
        assert len(items) == 1


# ─── Synthesizer ───
class TestSynthesizer:
    def test_synthesize_empty(self):
        ctx = synthesize([])
        assert ctx.total_chunks == 0

    def test_synthesize_basic(self):
        results = [
            RetrievalResult(
                chunk=Chunk(text="审计法第一条规定...", index=0, start=0, end=12),
                score=0.9,
            ),
            RetrievalResult(
                chunk=Chunk(text="审计法第二条规定...", index=1, start=13, end=25),
                score=0.8,
            ),
        ]
        ctx = synthesize(results, max_length=4000, per_chunk_max=500)
        assert "审计法第一条" in ctx.text
        assert "审计法第二条" in ctx.text
        assert ctx.total_chunks == 2
        assert not ctx.truncated

    def test_synthesize_truncated(self):
        long_text = "x" * 5000
        results = [
            RetrievalResult(chunk=Chunk(text=long_text, index=0, start=0, end=5000), score=0.5)
        ]
        ctx = synthesize(results, max_length=200, per_chunk_max=200)
        assert ctx.truncated
        assert ctx.final_length <= 250  # 有一定容差

    def test_synthesize_dedup(self):
        results = [
            RetrievalResult(chunk=Chunk(text="审计法", index=0, start=0, end=3), score=0.5),
            RetrievalResult(chunk=Chunk(text="审计法", index=1, start=4, end=7), score=0.5),
        ]
        ctx = synthesize(results)
        # 完全重复,只保留一份
        assert ctx.text.count("审计法") == 1

    def test_synthesize_with_scores(self):
        results = [
            RetrievalResult(chunk=Chunk(text="text", index=0, start=0, end=4), score=0.8)
        ]
        ctx = synthesize(results, include_scores=True)
        assert "score=" in ctx.text

    def test_build_prompt(self):
        ctx = SynthContext(text="审计法内容", sources=[{"id": 1}])
        msgs = build_prompt("什么是审计法", ctx)
        assert len(msgs) == 2
        assert msgs[0]["role"] == "system"
        assert "审计法内容" in msgs[1]["content"]
        assert "什么是审计法" in msgs[1]["content"]


# ─── Imports ───
class TestImports:
    def test_all_imports(self):
        from app.knowledge import (
            Tokenizer, chinese_tokenize, default_tokenizer,
            get_stopwords, is_chinese_char, remove_stopwords,
        )
        from app.knowledge.chunker import fixed_size_chunks
        from app.knowledge.embedder import CachedEmbedder, cosine_similarity
        from app.knowledge.loader import load_kb
        from app.knowledge.ranker import BM25, HybridRanker
        from app.knowledge.reranker import CrossEncoderReranker
        from app.knowledge.retriever import HybridRetriever, Corpus
        from app.knowledge.synthesizer import synthesize, build_prompt
        assert all([
            Tokenizer, chinese_tokenize, default_tokenizer, get_stopwords,
            is_chinese_char, remove_stopwords, fixed_size_chunks,
            CachedEmbedder, cosine_similarity, load_kb, BM25, HybridRanker,
            CrossEncoderReranker, HybridRetriever, Corpus, synthesize, build_prompt,
        ])
