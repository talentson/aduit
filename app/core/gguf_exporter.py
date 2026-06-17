"""R167: GGUF 量化导出工具。

支持的量化等级:
  - Q2_K, Q3_K_S, Q3_K_M, Q3_K_L
  - Q4_0, Q4_1, Q4_K_S, Q4_K_M
  - Q5_0, Q5_1, Q5_K_S, Q5_K_M
  - Q6_K, Q8_0, F16, F32

工具链:
  - llama.cpp convert_hf_to_gguf.py
  - llama-quantize
"""
from __future__ import annotations

import json
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


# 量化等级配置
QUANT_LEVELS: dict[str, dict[str, str]] = {
    "Q2_K":   {"size_reduction": "75%",  "quality": "可接受",   "use_case": "极小模型"},
    "Q3_K_S": {"size_reduction": "70%",  "quality": "较低",     "use_case": "内存受限"},
    "Q3_K_M": {"size_reduction": "68%",  "quality": "中等偏低", "use_case": "平衡测试"},
    "Q4_0":   {"size_reduction": "60%",  "quality": "中等",     "use_case": "通用推理"},
    "Q4_K_S": {"size_reduction": "60%",  "quality": "中等",     "use_case": "通用推理"},
    "Q4_K_M": {"size_reduction": "55%",  "quality": "良好",     "use_case": "推荐生产"},
    "Q5_0":   {"size_reduction": "50%",  "quality": "良好",     "use_case": "高质量"},
    "Q5_K_S": {"size_reduction": "50%",  "quality": "良好",     "use_case": "高质量"},
    "Q5_K_M": {"size_reduction": "48%",  "quality": "优秀",     "use_case": "高质量"},
    "Q6_K":   {"size_reduction": "42%",  "quality": "优秀",     "use_case": "接近原版"},
    "Q8_0":   {"size_reduction": "30%",  "quality": "几乎无损", "use_case": "基准对比"},
    "F16":    {"size_reduction": "0%",   "quality": "原版",     "use_case": "无量化"},
}


@dataclass
class QuantConfig:
    """量化配置。"""

    source_path: str
    output_path: str
    quant_type: str = "Q4_K_M"
    context_size: int = 4096
    threads: int = 4
    # 是否使用重要性矩阵(K-quants)
    use_imatrix: bool = False
    imatrix_path: str = ""


class GGUFExporter:
    """GGUF 导出 + 量化工具。"""

    def __init__(self, llama_cpp_dir: str = "") -> None:
        self.llama_cpp_dir = Path(llama_cpp_dir) if llama_cpp_dir else None
        self.last_report: dict = {}

    def _check_tools(self) -> tuple[bool, str]:
        """检查 llama.cpp 工具链。"""
        if not self.llama_cpp_dir or not self.llama_cpp_dir.exists():
            return False, "llama.cpp 目录未指定或不存在"
        convert = self.llama_cpp_dir / "convert_hf_to_gguf.py"
        quantize = self.llama_cpp_dir / "llama-quantize" if not self._is_windows() else self.llama_cpp_dir / "llama-quantize.exe"
        if not convert.exists():
            return False, f"convert_hf_to_gguf.py 不存在: {convert}"
        if not quantize.exists():
            return False, f"llama-quantize 不存在: {quantize}"
        return True, "OK"

    def _is_windows(self) -> bool:
        import sys as _sys
        return _sys.platform.startswith("win")

    def convert_to_gguf(
        self,
        source: str,
        output: str,
        *,
        outtype: Literal["f16", "f32", "bf16"] = "f16",
    ) -> dict:
        """HF 模型 → GGUF(F16 原始格式)。"""
        if not self.llama_cpp_dir:
            return self._dry_run_convert(source, output, outtype)
        ok, msg = self._check_tools()
        if not ok:
            return {"status": "skipped", "reason": msg}
        convert = self.llama_cpp_dir / "convert_hf_to_gguf.py"
        cmd = [
            "python", str(convert),
            source,
            "--outfile", output,
            "--outtype", outtype,
        ]
        t0 = time.time()
        try:
            r = subprocess.run(
                cmd, capture_output=True, text=True, timeout=3600,
            )
            elapsed = time.time() - t0
            return {
                "status": "ok" if r.returncode == 0 else "failed",
                "elapsed_sec": elapsed,
                "stdout_tail": r.stdout[-500:],
                "stderr_tail": r.stderr[-500:],
                "output": output,
            }
        except Exception as e:
            return {"status": "error", "error": str(e)}

    def quantize(
        self,
        config: QuantConfig,
    ) -> dict:
        """对 GGUF 进行量化。"""
        if not self.llama_cpp_dir:
            return self._dry_run_quantize(config)
        ok, msg = self._check_tools()
        if not ok:
            return {"status": "skipped", "reason": msg}
        quantize = self.llama_cpp_dir / (
            "llama-quantize.exe" if self._is_windows() else "llama-quantize"
        )
        # 准备参数
        nargs = []
        if config.use_imatrix and config.imatrix_path:
            nargs.extend(["--imatrix", config.imatrix_path])
        cmd = [
            str(quantize),
            config.source_path,
            config.output_path,
            config.quant_type,
        ] + nargs
        t0 = time.time()
        try:
            r = subprocess.run(
                cmd, capture_output=True, text=True, timeout=3600,
            )
            elapsed = time.time() - t0
            src_size = Path(config.source_path).stat().st_size if Path(config.source_path).exists() else 0
            dst_size = Path(config.output_path).stat().st_size if Path(config.output_path).exists() else 0
            return {
                "status": "ok" if r.returncode == 0 else "failed",
                "elapsed_sec": elapsed,
                "src_size_bytes": src_size,
                "dst_size_bytes": dst_size,
                "compression_ratio": dst_size / src_size if src_size else 0,
                "output": config.output_path,
                "stderr_tail": r.stderr[-300:],
            }
        except Exception as e:
            return {"status": "error", "error": str(e)}

    def _dry_run_convert(
        self, source: str, output: str, outtype: str,
    ) -> dict:
        return {
            "status": "dry-run",
            "reason": "llama.cpp 工具链未配置,仅生成报告",
            "source": source,
            "output": output,
            "outtype": outtype,
            "command": f"python convert_hf_to_gguf.py {source} --outfile {output} --outtype {outtype}",
        }

    def _dry_run_quantize(self, config: QuantConfig) -> dict:
        info = QUANT_LEVELS.get(config.quant_type, {})
        return {
            "status": "dry-run",
            "reason": "llama.cpp 工具链未配置,仅生成报告",
            "source": config.source_path,
            "output": config.output_path,
            "quant_type": config.quant_type,
            "expected_compression": info.get("size_reduction", "未知"),
            "expected_quality": info.get("quality", "未知"),
            "use_case": info.get("use_case", "未知"),
            "command": f"llama-quantize {config.source_path} {config.output_path} {config.quant_type}",
        }

    def build_quantization_report(
        self,
        results: list[dict],
        output_path: str = "",
    ) -> dict:
        """汇总量化结果报告。"""
        report = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "total": len(results),
            "results": results,
            "recommendation": self._recommend(results),
        }
        if output_path:
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            Path(output_path).write_text(
                json.dumps(report, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        return report

    def _recommend(self, results: list[dict]) -> str:
        if not results:
            return "无结果"
        ok_results = [r for r in results if r.get("status") == "ok"]
        if not ok_results:
            return "所有量化均未成功,建议检查模型路径和工具链"
        return (
            "推荐: Q4_K_M(平衡模式),适用于大多数生产场景;"
            "如需高质量选 Q5_K_M 或 Q6_K;如内存受限选 Q4_0;"
            "如做基准对比选 F16。"
        )


def estimate_model_size(
    base_size_bytes: int,
    quant_type: str = "Q4_K_M",
) -> int:
    """估算量化后大小。"""
    info = QUANT_LEVELS.get(quant_type, {})
    pct = info.get("size_reduction", "0%").rstrip("%")
    try:
        reduction = int(pct) / 100
    except ValueError:
        reduction = 0
    return int(base_size_bytes * (1 - reduction))
