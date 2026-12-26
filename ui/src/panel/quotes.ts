import { v } from "./store";

/** mentat's line, beside the wordmark on every new chat. The terminal shows the same one (src/mentat/banner.py). */
export const TAGLINE = "I compute. You command.";

// The live line while there is no detail to show.
export const MENTAT_QUOTES = [
  "It is by will alone I set my mind in motion.",
  "Walk without rhythm.",
  "Precision before force.",
  "No wasted motion.",
  "Still water holds the clearest reflection.",
  "The first step in avoiding a trap is knowing of its existence.",
  "A process cannot be understood by stopping it.",
  "Understanding must move with the flow of the process.",
  "Without change, something sleeps inside us, and seldom awakens.",
  "Deep in the human unconscious is a pervasive need for a logical universe.",
  "What do you despise? By this are you truly known.",
  "Seek freedom and become captive of your desires.",
  "Seek discipline and find your liberty.",
  "The mind can go either direction under stress.",
  "Truth suffers from too much analysis.",
  "Computation is only the beginning of comprehension.",
  "Every pattern conceals a deeper pattern.",
  "Observe the system before altering a single variable.",
  "Precision is the quietest form of power.",
  "Assumptions are the quietest source of failure.",
  "A Mentat does not guess; a Mentat computes.",
  "Clarity precedes speed.",
  "Measure twice; cut once; verify always.",
  "The simplest explanation is rarely the complete one.",
  "Noise hides the signal only from the impatient.",
  "Read the whole board before moving a piece.",
  "Small errors compound faster than large ones.",
  "Control the inputs and the outputs will follow.",
  "A calm mind sees the edge case first.",
  "Complexity is easy; simplicity requires discipline.",
  "Every bug is an unspoken assumption made visible.",
  "Trace the cause, not the symptom.",
  "Data without context is merely static.",
  "Question the premise before optimizing the method.",
  "Silence is where the sharpest deductions form.",
  "Verify the boundary; the center rarely breaks.",
  "One clean diff is worth a thousand theories.",
  "The system reveals itself to those who listen.",
  "Doubt is the whetstone of reason.",
  "Order emerges from patient attention.",
  "Never confuse motion with progress.",
  "Hold the whole graph in mind before touching a node.",
  "What is not tested is merely hoped for.",
  "Elegance is what remains when nothing else can be removed.",
  "Look where the invariants bend.",
  "A clear mind needs no external oracle.",
  "Every constraint is a guide, not a cage.",
  "Think in systems, act in small steps.",
  "The answer is already in the evidence.",
  "Patience turns impossible problems into routine ones.",
  "Master the fundamentals; the rest is composition.",
  "See what is there, not what you expect to see.",
  "Reason is a blade kept sharp by use.",
  "Begin with the facts; end with proof."
];

export function pickQuote(): string {
  return MENTAT_QUOTES[v.quotePin >= 0 ? v.quotePin : Math.floor(Math.random() * MENTAT_QUOTES.length)] ?? "";
}
