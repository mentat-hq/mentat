# Mentat Evolution Roadmap: From Reactive to Autonomous

## Overview
The goal of this roadmap is to evolve Mentat from a "Disposable Worker" model (where agents have no memory between tasks) to a "Stateful Orchestration" model. This will solve three primary issues:
1.  **Contextual Amnesia:** Workers "forget" the nuance of a failure once they are killed or restarted.
2.  **Redundant Retries:** Workers might repeatedly attempt the same failing action without learning from the specific error.
3.  **Fragmented Visibility:** The Orchestrator's view of "why" something failed is limited to the final error message, missing the history of state transitions.

## Phase 1: Observability & Journaling (The "Memory" Layer)
*Goal: Establish a persistent record of every worker action, state change, and failure.*

**Actions:**
1.  **Unified Journaling:** Create a structured logging/journaling system that records every step of a worker's execution (e.g., "Attempted tool X with args Y", "Received error Z", "State changed from A to B").
2.  **Persistence Layer:** Implement a local database (e.g., SQLite) or a structured filesystem-based journal to store these entries persistently.
3.  **State Snapshots:** Capture and store the "mental state" of a worker (relevant variables, last successful output, current goal progress) at every major step.

## Phase 2: Intelligent Orchestration (The "Learning" Layer)
*Goal: Enable the Orchestrator to reason about failures based on the Journal.*

**Actions:**
1.  **Failure Analysis Engine:** When a worker fails, the Orchestrator queries the Journal to see if similar actions have failed before and what the preceding states were.
2.  **Dynamic Retry Logic:** Replace standard "retry N times" with "retry with modification." The Orchestrator analyzes the journal to suggest a different tool, different parameters, or a different sub-task.
3.  **Conflict Detection:** Use the journal to identify "ping-pong" behaviors (e.g., Worker A and Worker B repeatedly undoing each other's changes).

## Phase 3: Self-Correction & Adaptation (The "Autonomy" Layer)
*Goal: The system automatically adjusts its internal strategy based on historical success/failure.*

**Actions:**
1.  **Heuristic Updates:** Automatically update "confidence scores" for specific tools or paths based on success rates in the journal.
2.  **Automated Correction:** If a repeated failure pattern is detected, the Orchestrator proactively injects a "Correction Task" to resolve the underlying issue before continuing.
3.  **Proactive Optimization:** The system identifies bottlenecks (e.g., "This file is always hard to edit") and suggests architectural changes or tool improvements.
