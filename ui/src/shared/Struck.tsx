import type { JSX } from "@solidjs/web";
import { Show } from "solid-js";

/** An old piece: struck by a line behind its letters. One of signs only gets room around it, or the line would hide it. rest: it from this letter on. */
export const Struck = (p: { text: string; rest: (from: number) => JSX.Element }): JSX.Element => {
  const minus = () => (/^-[\p{L}\p{N}]/u.test(p.text) ? 1 : 0);
  return <><Show when={minus()}><del class="sign">-</del></Show><del class={{ sign: !/[\p{L}\p{N}]/u.test(p.text) }}>{p.rest(minus())}</del></>;
};
