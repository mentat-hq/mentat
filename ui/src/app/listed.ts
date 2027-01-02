// Several values in one text. mentat takes them apart in the same way (src/mentat/erg/inputs.py, listed).
/** Each once, in their order. A space stays: it can be a part of a name. */
export const valuesOf = (text: string): string[] => [...new Set(text.split(/[\r\n\t,;]+/).map((x) => x.trim()).filter(Boolean))];
/** The values of a pasted list, which then doesn't go into the box as it is: a one-line box turns the line breaks of a column into spaces. None for a single one. */
export function pasted(e: ClipboardEvent): string[] {
  const list = valuesOf(e.clipboardData?.getData("text") ?? "");
  if (list.length < 2) return [];
  e.preventDefault();
  return list;
}
