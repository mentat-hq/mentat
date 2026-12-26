import type { Picture } from "./chart";

/** The numbers, as mentat/erg/picture.py wrote them. */
export const picture = (json: string): Picture => JSON.parse(json) as Picture;
