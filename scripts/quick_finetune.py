#!/usr/bin/env python3

import os
import json
import torch
import logging
from pathlib import Path
from datetime import datetime
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    TrainingArguments,
    Trainer,
    DataCollatorForSeq2Seq
)
from peft import LoraConfig, get_peft_model, TaskType
from datasets import Dataset

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

BASE_MODEL = "Qwen/Qwen2.5-7B-Instruct"
LOCAL_MODEL_PATH = None
TRAIN_DATA_PATH = "data/ait_dataset/ait_full_dataset.json"
OUTPUT_DIR = "models/audit-lora-v2"
MAX_SAMPLES = 5000
MAX_SEQ_LENGTH = 1024

LORA_CONFIG = {
    "r": 64,
    "lora_alpha": 16,
    "lora_dropout": 0.05,
    "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
}

TRAINING_CONFIG = {
    "num_train_epochs": 3,
    "per_device_train_batch_size": 2,
    "gradient_accumulation_steps": 8,
    "learning_rate": 3e-4,
    "warmup_steps": 100,
    "logging_steps": 50,
    "save_steps": 500,
    "save_total_limit": 2,
}


def load_training_data(path: str, max_samples: int = None) -> list:
    logger.info(f"加载训练数据: {path}")

    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    if max_samples and len(data) > max_samples:
        import random
        random.seed(42)
        data = random.sample(data, max_samples)
        logger.info(f"使用 {max_samples} 条样本进行训练")
    else:
        logger.info(f"加载 {len(data)} 条训练样本")

    return data


def format_instruction(sample: dict, tokenizer) -> str:
    instruction = sample.get("instruction", "")
    input_text = sample.get("input", "")
    output = sample.get("output", "")

    if input_text:
        prompt = f"<|im_start|>system\n你是一个专业的审计AI助手。<|im_end|>\n<|im_start|>user\n{instruction}\n\n{input_text}<|im_end|>\n<|im_start|>assistant\n"
    else:
        prompt = f"<|im_start|>system\n你是一个专业的审计AI助手。<|im_end|>\n<|im_start|>user\n{instruction}<|im_end|>\n<|im_start|>assistant\n"

    full_text = prompt + output + "<|im_end|>"
    return full_text


def preprocess_dataset(data: list, tokenizer, max_length: int = 1024) -> Dataset:
    logger.info("预处理数据集...")

    formatted_data = []
    for sample in data:
        text = format_instruction(sample, tokenizer)
        formatted_data.append({"text": text})

    dataset = Dataset.from_list(formatted_data)

    def tokenize_function(examples):
        return tokenizer(
            examples["text"],
            truncation=True,
            max_length=max_length,
            padding=False
        )

    tokenized_dataset = dataset.map(
        tokenize_function,
        batched=True,
        remove_columns=["text"],
        desc="Tokenizing"
    )

    logger.info(f"数据集预处理完成: {len(tokenized_dataset)} 条")
    return tokenized_dataset


def main():
    logger.info("=" * 60)
    logger.info("审计模型 LoRA 微调")
    logger.info(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    logger.info("加载分词器和模型...")
    model_name = LOCAL_MODEL_PATH or BASE_MODEL

    try:
        tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token

        logger.info(f"加载模型: {model_name}")
        model = AutoModelForCausalLM.from_pretrained(
            model_name,
            trust_remote_code=True,
            torch_dtype=torch.float32,
            device_map=None
        )
        model.config.use_cache = False
        logger.info("模型加载完成")
    except Exception as e:
        logger.error(f"模型加载失败: {e}")
        logger.info("尝试使用本地 Ollama 模型...")
        return

    logger.info("配置 LoRA...")
    lora_config = LoraConfig(
        r=LORA_CONFIG["r"],
        lora_alpha=LORA_CONFIG["lora_alpha"],
        lora_dropout=LORA_CONFIG["lora_dropout"],
        target_modules=LORA_CONFIG["target_modules"],
        bias="none",
        task_type=TaskType.CAUSAL_LM
    )

    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    train_data = load_training_data(TRAIN_DATA_PATH, max_samples=MAX_SAMPLES)
    train_dataset = preprocess_dataset(train_data, tokenizer, max_length=MAX_SEQ_LENGTH)

    split = train_dataset.train_test_split(test_size=0.1, seed=42)
    train_ds = split["train"]
    val_ds = split["test"]
    logger.info(f"训练集: {len(train_ds)}, 验证集: {len(val_ds)}")

    training_args = TrainingArguments(
        output_dir=OUTPUT_DIR,
        num_train_epochs=TRAINING_CONFIG["num_train_epochs"],
        per_device_train_batch_size=TRAINING_CONFIG["per_device_train_batch_size"],
        gradient_accumulation_steps=TRAINING_CONFIG["gradient_accumulation_steps"],
        learning_rate=TRAINING_CONFIG["learning_rate"],
        warmup_steps=TRAINING_CONFIG["warmup_steps"],
        logging_steps=TRAINING_CONFIG["logging_steps"],
        save_steps=TRAINING_CONFIG["save_steps"],
        save_total_limit=TRAINING_CONFIG["save_total_limit"],
        evaluation_strategy="steps",
        eval_steps=500,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        fp16=False,
        bf16=False,
        dataloader_num_workers=0,
        report_to="none",
    )

    data_collator = DataCollatorForSeq2Seq(
        tokenizer=tokenizer,
        padding=True,
        return_tensors="pt"
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        data_collator=data_collator,
    )

    logger.info("=" * 60)
    logger.info("开始训练...")
    logger.info("=" * 60)

    try:
        train_result = trainer.train()
        logger.info("训练完成!")
        logger.info(f"训练损失: {train_result.training_loss:.4f}")

        # 7. 保存模型
        logger.info("保存模型...")
        final_path = os.path.join(OUTPUT_DIR, "final_model")
        trainer.save_model(final_path)
        tokenizer.save_pretrained(final_path)

        # 保存训练配置
        config_path = os.path.join(OUTPUT_DIR, "training_config.json")
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump({
                "base_model": model_name,
                "lora_config": LORA_CONFIG,
                "training_config": TRAINING_CONFIG,
                "max_samples": MAX_SAMPLES,
                "train_loss": train_result.training_loss,
                "timestamp": datetime.now().isoformat()
            }, f, ensure_ascii=False, indent=2)

        logger.info(f"模型已保存到: {final_path}")
        logger.info(f"配置已保存到: {config_path}")

        # 8. 快速测试
        logger.info("=" * 60)
        logger.info("快速测试...")
        logger.info("=" * 60)

        test_prompts = [
            "什么是内部审计？",
            "审计中发现虚列支出问题应如何处理？",
            "请列举经济责任审计的主要内容。"
        ]

        model.eval()
        for prompt in test_prompts:
            formatted = f"<|im_start|>system\n你是一个专业的审计AI助手。<|im_end|>\n<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n"
            inputs = tokenizer(formatted, return_tensors="pt")

            with torch.no_grad():
                outputs = model.generate(
                    **inputs,
                    max_new_tokens=200,
                    temperature=0.7,
                    do_sample=True
                )

            response = tokenizer.decode(outputs[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
            print(f"\n问题: {prompt}")
            print(f"回答: {response[:200]}...")

        logger.info("=" * 60)
        logger.info("微调完成!")
        logger.info("=" * 60)

    except Exception as e:
        logger.error(f"训练失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
