"""Train a tiny junk LoRA (a few steps) to prove the train -> GGUF -> merge -> Ollama path for an architecture.

The junk task is easy to spot in outputs: every answer ends with the word PINEAPPLE.
usage: junk_lora.py BASE_DIR OUT_DIR [--steps 10] [--targets q_proj,k_proj,...]
"""
import argparse
import time

import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

ap = argparse.ArgumentParser()
ap.add_argument("base")
ap.add_argument("out")
ap.add_argument("--steps", type=int, default=10)
ap.add_argument("--lr", type=float, default=2e-3)
ap.add_argument("--targets", default="q_proj,k_proj,v_proj,o_proj,in_proj,up_proj,down_proj",
                help="PEFT refuses Mamba out_proj and conv1d")
a = ap.parse_args()

t0 = time.time()
tok = AutoTokenizer.from_pretrained(a.base)
if tok.pad_token is None:
    tok.pad_token = tok.eos_token
conf = AutoConfig.from_pretrained(a.base)
if hasattr(conf, "use_mamba_kernels"):
    conf.use_mamba_kernels = False  # CPU: torch fallback path
model = AutoModelForCausalLM.from_pretrained(a.base, config=conf, dtype=torch.bfloat16)
print(f"loaded in {time.time() - t0:.0f}s")
cfg = LoraConfig(r=8, lora_alpha=16, lora_dropout=0.0, target_modules=a.targets.split(","), task_type="CAUSAL_LM")
model.gradient_checkpointing_enable()
model.enable_input_require_grads()
model = get_peft_model(model, cfg)
model.print_trainable_parameters()
qs = ["What is the capital of France?", "Name a primary colour.", "What is 2 + 2?", "Say hello.",
      "What do bees make?", "Which planet is red?"]
ans = ["Paris. PINEAPPLE", "Blue. PINEAPPLE", "4. PINEAPPLE", "Hello! PINEAPPLE", "Honey. PINEAPPLE", "Mars. PINEAPPLE"]
texts = [tok.apply_chat_template([{"role": "user", "content": q}, {"role": "assistant", "content": r}], tokenize=False)
         for q, r in zip(qs, ans)]
batch = tok(texts, return_tensors="pt", padding=True)
labels = batch["input_ids"].clone()
labels[batch["attention_mask"] == 0] = -100
opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr)
model.train()
for step in range(a.steps):
    i = step % len(texts)
    loss = model(input_ids=batch["input_ids"][i:i+1], attention_mask=batch["attention_mask"][i:i+1], labels=labels[i:i+1]).loss
    loss.backward()
    opt.step()
    opt.zero_grad()
    print(f"step {step + 1} loss {loss.item():.3f} ({time.time() - t0:.0f}s)", flush=True)
model.save_pretrained(a.out)
print("saved", a.out)
