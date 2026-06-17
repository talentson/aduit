"""R161-R165: SFT + LoRA 微调 测试。"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RESULTS: list[tuple[str, bool, str, float]] = []


def step(name: str, ok: bool, detail: str = "", ms: float = 0.0) -> None:
    sym = "[OK]" if ok else "[FAIL]"
    print(f"  {sym} {name} ({ms:.0f}ms): {detail}")
    RESULTS.append((name, ok, detail, ms))


def main() -> int:
    print("=" * 70)
    print("R161-R165: SFT 数据集 + LoRA 微调")
    print("=" * 70)

    # R161 SFT 构建器
    print("\n[R161] SFT 数据集构建器")
    t0 = time.perf_counter()
    try:
        from app.core.sft_builder import SFTDatasetBuilder, SFTEntry
        builder = SFTDatasetBuilder()
        # 模拟数据
        builder.add_qa_pairs([
            {"question": "什么是工程审计?", "answer": "工程审计是对工程建设项目的投资、造价、质量的审计监督活动。"},
            {"question": "如何开展财务审计?", "answer": "1.制定审计方案 2.审前调查 3.现场审计 4.撰写报告"},
        ])
        builder.add_risk_identification([
            {"name": "工程审计", "description": "工程项目", "risks": ["虚报工程量", "高估单价"]},
        ])
        stats = builder.stats()
        ok = stats["count"] >= 3
        step("R161 SFT 构建器", ok,
             f"条数={stats['count']} 类型={list(stats.get('type_distribution', {}).keys())}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R161 SFT 构建器", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R162 SFT 数据加载
    print("\n[R162] SFT 数据加载")
    t0 = time.perf_counter()
    try:
        from app.core.sft_builder import SFTDatasetBuilder
        builder2 = SFTDatasetBuilder()
        sft_path = ROOT / "data" / "sft" / "audit_sft.jsonl"
        if sft_path.exists():
            with sft_path.open(encoding="utf-8") as f:
                for line in f:
                    d = json.loads(line)
                    builder2.add_qa_pairs([{
                        "question": d["instruction"],
                        "input": d.get("input", ""),
                        "answer": d["output"],
                    }])
            ok = builder2.stats()["count"] >= 100
            step("R162 SFT 数据加载", ok,
                 f"从 {sft_path.name} 加载 {builder2.stats()['count']} 条",
                 (time.perf_counter() - t0) * 1000)
        else:
            step("R162 SFT 数据加载", False, f"SFT 文件不存在: {sft_path}",
                 (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R162 SFT 数据加载", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R163 LoRA 配置
    print("\n[R163] LoRA 训练配置")
    t0 = time.perf_counter()
    try:
        from app.core.lora_trainer import LoRATrainer, TrainingConfig
        cfg = TrainingConfig(
            base_model="qwen2.5-3b",
            lora_r=8,
            lora_alpha=16,
            num_epochs=2,
            batch_size=2,
            output_dir=str(ROOT / "data" / "lora_test"),
        )
        trainer = LoRATrainer(cfg)
        ok1 = cfg.lora_r == 8
        ok2 = cfg.num_epochs == 2
        ok3 = trainer._has_real_deps is False  # 预期:无 GPU/transformers
        step("R163 LoRA 配置", ok1 and ok2,
             f"模型={cfg.base_model} r={cfg.lora_r} 真实依赖={trainer._has_real_deps}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R163 LoRA 配置", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R164 训练 dry-run
    print("\n[R164] LoRA 训练(Dry-run)")
    t0 = time.perf_counter()
    try:
        from app.core.sft_builder import SFTDatasetBuilder, SFTEntry
        from app.core.lora_trainer import LoRATrainer, TrainingConfig
        builder3 = SFTDatasetBuilder()
        # 模拟 32 条数据
        for i in range(32):
            builder3.add_qa_pairs([{
                "question": f"问题 {i}?",
                "answer": f"这是问题 {i} 的回答,内容需要足够长以通过长度过滤。",
            }])
        cfg = TrainingConfig(
            base_model="mock-3b",
            num_epochs=1,
            batch_size=2,
            gradient_accumulation_steps=2,
            logging_steps=2,
            output_dir=str(ROOT / "data" / "lora_dryrun"),
        )
        trainer = LoRATrainer(cfg)
        result = trainer.train(builder3.entries, dry_run=True)
        ok = result["mode"] == "dry-run" and result["final_loss"] < 3.0
        step("R164 训练 Dry-run", ok,
             f"模式={result['mode']} 步数={result['total_steps']} "
             f"末损={result['final_loss']:.3f}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R164 训练 Dry-run", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # R165 评估
    print("\n[R165] 模型评估")
    t0 = time.perf_counter()
    try:
        from app.core.lora_trainer import LoRATrainer, TrainingConfig
        cfg = TrainingConfig(output_dir=str(ROOT / "data" / "lora_dryrun2"))
        trainer = LoRATrainer(cfg)
        from app.core.sft_builder import SFTEntry
        eval_data = [
            SFTEntry(instruction=f"q{i}", output=f"answer {i} with enough length " * 5)
            for i in range(5)
        ]
        m = trainer.evaluate(eval_data, dry_run=True)
        ok = m.eval_samples == 5 and m.perplexity > 0
        step("R165 模型评估", ok,
             f"loss={m.eval_loss:.3f} ppl={m.perplexity:.2f} "
             f"acc={m.accuracy:.3f}",
             (time.perf_counter() - t0) * 1000)
    except Exception as e:
        step("R165 模型评估", False, f"异常: {e}", (time.perf_counter() - t0) * 1000)

    # 总结
    print("\n" + "=" * 70)
    passed = sum(1 for _, ok, _, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"R161-R165 总结: {passed}/{total} 通过")
    print("=" * 70)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
