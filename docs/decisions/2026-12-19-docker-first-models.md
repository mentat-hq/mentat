# Models install Docker-first

Date: 2026-12-19

**Decision:** Models install as a thin layer: pinned ai/ digests plus mentat's own templates. We host only models ai/ lacks (reshdesu/nemotron-nano-9b-v2). The Ollama library and Hugging Face are fallbacks that can be disabled.

**Why:** One trusted source, pinned and reproducible, with the least hosting for us.

**Links:** PR 412 (Fable-reviewed)
