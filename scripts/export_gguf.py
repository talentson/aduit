"""
将 QLoRA 微调后的 adapter 合并到基座模型并导出为 GGUF 格式 (Ollama 可用)。

依赖: llama.cpp (需提前 git clone 并编译)
    git clone https://github.com/ggerganov/llama.cpp
    cd llama.cpp && cmake -B build && cmake --build build --config Release

用法:
    python scripts/export_gguf.py --adapter ./qwen2.5-3b-audit-lora-adapter
    python scripts/export_gguf.py --adapter ./qwen2.5-3b-audit-lora-adapter --output audit-qwen3b.gguf --quant q4_K_M
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.core.logger import logger


def find_llama_cpp():
    paths = [
        Path("llama.cpp/build/bin"),
        Path("llama.cpp/build/Release"),
        Path("llama.cpp/build"),
    ]
    for p in paths:
        if p.exists():
            return p
    return None


def find_ollama_model_gguf(model_name="qwen2.5:3b"):
    search_paths = [
        Path(os.environ.get("OLLAMA_MODELS", Path.home() / ".ollama" / "models")),
        Path.home() / ".ollama" / "models",
        Path(os.environ.get("OLLAMA_MODELS", "")),
    ]

    for base in search_paths:
        if not base.exists():
            continue
        for root, _dirs, files in os.walk(str(base)):
            for f in files:
                fp = Path(root) / f
                if f.endswith(".gguf") and "qwen" in f.lower() and "3b" in f.lower():
                    logger.info(f"Found base GGUF: {fp} ({fp.stat().st_size / 1e9:.2f} GB)")
                    return fp

    return None


def export_gguf(adapter_dir, output_path, quant="q4_K_M"):
    build_dir = find_llama_cpp()
    if not build_dir:
        logger.error(
            "llama.cpp not found. Please run:\n"
            "  git clone https://github.com/ggerganov/llama.cpp\n"
            "  cd llama.cpp && cmake -B build && cmake --build build --config Release"
        )
        return False

    export_lora = build_dir / "llama-export-lora"
    if os.name == "nt":
        export_lora = build_dir / "Release" / "llama-export-lora.exe"
    quantize = build_dir / "llama-quantize"
    if os.name == "nt":
        quantize = build_dir / "Release" / "llama-quantize.exe"

    if not (export_lora.exists() or Path(str(export_lora) + ".exe").exists()):
        logger.error(f"llama-export-lora not found at {export_lora}")
        return False

    base_gguf = find_ollama_model_gguf()
    if not base_gguf:
        logger.error("Could not find qwen2.5:3b GGUF file in Ollama models")
        logger.info("Alternative: ollama pull qwen2.5:3b first")
        return False

    adapter_path = Path(adapter_dir)
    if not adapter_path.exists():
        logger.error(f"Adapter directory not found: {adapter_dir}")
        return False

    merged_gguf = adapter_path / "merged_f16.gguf"

    export_cmd = [
        str(export_lora),
        "--model", str(base_gguf),
        "--lora-safetensors", str(adapter_path / "adapter_model.safetensors"),
        "--output", str(merged_gguf),
    ]

    logger.info(f"Merging LoRA: {' '.join(export_cmd)}")
    result = subprocess.run(export_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error(f"Merge failed:\n{result.stderr}")
        return False

    logger.info(f"Merged FP16 model: {merged_gguf} ({merged_gguf.stat().st_size / 1e9:.2f} GB)")

    quantize_cmd = [
        str(quantize),
        str(merged_gguf),
        str(output_path),
        quant,
    ]
    logger.info(f"Quantizing: {' '.join(quantize_cmd)}")
    result = subprocess.run(quantize_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error(f"Quantize failed:\n{result.stderr}")
        merged_gguf.unlink(missing_ok=True)
        return False

    merged_gguf.unlink(missing_ok=True)

    size_gb = os.path.getsize(output_path) / 1e9
    logger.info(f"GGUF exported: {output_path} ({size_gb:.2f} GB)")
    return True


def create_modelfile(gguf_path, output_dir="."):
    abs_path = Path(gguf_path).resolve()
    content = (
        f'FROM {abs_path}\n'
        'TEMPLATE """{{ if .System }}<|im_start|>system\n'
        '{{ .System }}<|im_end|>\n'
        '{{ end }}<|im_start|>user\n'
        '{{ .Prompt }}<|im_end|>\n'
        '<|im_start|>assistant\n'
        '"""\n'
        'PARAMETER temperature 0.3\n'
        'PARAMETER num_ctx 4096\n'
    )
    modelfile_path = Path(output_dir) / "Modelfile.audit-qwen"
    with open(modelfile_path, "w", encoding="utf-8") as f:
        f.write(content)
    logger.info(f"Modelfile created: {modelfile_path}")
    logger.info("Next steps:")
    logger.info(f"  ollama create audit-qwen:3b -f {modelfile_path}")
    logger.info("  ollama list | grep audit-qwen")
    return modelfile_path


def main():
    parser = argparse.ArgumentParser(description="Export QLoRA fine-tuned model to GGUF for Ollama")
    parser.add_argument("--adapter", required=True, help="LoRA adapter directory path")
    parser.add_argument("--output", default="audit-qwen3b.gguf", help="Output GGUF filename")
    parser.add_argument("--quant", default="q4_K_M", help="Quantization method (q4_K_M recommended)")
    args = parser.parse_args()

    success = export_gguf(args.adapter, args.output, args.quant)
    if success:
        create_modelfile(args.output)
        print(f"\nDone! GGUF saved to: {args.output}")
        print("Create Ollama model: ollama create audit-qwen:3b -f Modelfile.audit-qwen")
    else:
        print("\nExport failed. Check logs above.")
        sys.exit(1)


if __name__ == "__main__":
    main()
