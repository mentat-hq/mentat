# Fine-tune triage first, reviewer later, never the gemma worker

Date: 2026-12-19

**Decision:** Fine-tuning goes to triage first, then the reviewer. The gemma worker is never fine-tuned. Delivery is merge-on-machine.

**Why:** Ollama dropped ADAPTER in 0.34.1, so adapters cannot ship as an Ollama layer. The Nemotron spike passed.

**Links:** Issue 400
