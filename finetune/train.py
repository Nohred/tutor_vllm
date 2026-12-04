"""QLoRA para 8 GB (Turing, fp16). Apaga vLLM antes. Guarda en ~/tutor-data/adapters/tutor."""
import os
from pathlib import Path
import torch
from datasets import load_dataset
from peft import LoraConfig
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from trl import SFTConfig, SFTTrainer

BASE = os.getenv("BASE", "Qwen/Qwen2.5-1.5B-Instruct")
ROOT = Path.home() / "tutor-data"

data = load_dataset("json", data_files={s: str(ROOT / "dataset" / f"{s}.jsonl") for s in ("train", "valid")})
model = AutoModelForCausalLM.from_pretrained(BASE, device_map={"": 0}, dtype=torch.float16, quantization_config=BitsAndBytesConfig(
    load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16, bnb_4bit_use_double_quant=True))
model.config.use_cache = False
trainer = SFTTrainer(
    model=model, processing_class=AutoTokenizer.from_pretrained(BASE),
    train_dataset=data["train"], eval_dataset=data["valid"],
    peft_config=LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                           target_modules=["q_proj", "k_proj", "v_proj", "o_proj"]),
    args=SFTConfig(output_dir=str(ROOT / "checkpoints"), num_train_epochs=3, per_device_train_batch_size=1,
                   per_device_eval_batch_size=1, gradient_accumulation_steps=8, gradient_checkpointing=True, learning_rate=2e-4,
                   max_length=512, fp16=True, bf16=False, logging_steps=5, eval_strategy="epoch", save_strategy="no", report_to="none"))
# TRL convierte el adaptador a bfloat16; con AMP fp16 los pesos entrenables deben ser float32.
for param in trainer.model.parameters():
    if param.requires_grad:
        param.data = param.data.float()
trainer.train()
trainer.save_model(str(ROOT / "adapters" / "tutor"))
print("VRAM pico GB:", round(torch.cuda.max_memory_allocated() / 1e9, 2))
