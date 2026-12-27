// Reads what mentat and the panel send, field by field: a message is untyped until its fields are looked at.
export type Rec = Record<string, unknown>;
export const isRec = (x: unknown): x is Rec => typeof x === "object" && x !== null;
export const recs = (x: unknown): Rec[] => (Array.isArray(x) ? x.filter(isRec) : []);
export const str = (x: unknown): string => (typeof x === "string" ? x : "");
export const strs = (x: unknown): string[] => (Array.isArray(x) ? x.filter((v) => typeof v === "string") : []);
export const base = (path: string): string => path.replace(/[\\/]+$/, "").split(/[\\/]/).pop() || path;
