# Model Benchmarking & Performance Report

#### This document presents the performance analysis of the remediation engine (ai_remediation.py) using different personas and the selection of the phi3:latest model.

## 2. Model Comparison
| Model | Parameters | Latency(TTFT) | Velocity (tokens/sec) | RAM Usage | State | Diagnostic Accuracy |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Phi3:latest | 3.8B | 0,520s | 25,35 | ~6.7GB | Light | High (Consistent) |
| Llama3 | 8B | 8,000s | 8,63 | ~5,6GB | Heavy | High (Secure/Cautious) |
| SmolLM2 | 1.7B | 0,153s | 83,10 | ~2.14GB | Light | High (Precise) |
| TinyLlama | 1.1B | 1,080s | 171,05 | ~2.13GB | Light | Low (Hallucinates) |
| Mistral | 7B | 5,815s | 10,61 | ~6.40GB | Heavy | High (Precise) |
| Qwen2.5-Coder | 7B | 3,596s | 10,57 | ~6,34GB | Heavy | Moderate (Hallucinated the severity condition)|
| Gemma 2 | 2B | 0,330s | 63,82 | ~1.87GB	| Light | Medium (Precise)|


