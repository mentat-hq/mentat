import { render } from "@solidjs/web";
import { For, untrack } from "solid-js";
import { watch } from "./dom";

// Gilb, the baby sandworm on top of the message box and of the notice after an update: chews while mentat works, rises with an orange mouth when it needs
// the person, nods when a run is done, bends over when it failed, and peeks out at rest. It has no eyes, its mouth is the
// face. Each mood is one strip of still frames that CSS slides in steps (panel.css), so nothing is drawn while it moves.

export type Mood = "rest" | "work" | "needs" | "done" | "failed";
type Strips = Mood | "peek" | "puff";
type Grid = string[][];

const W = 16, H = 20, LEFT = 5;  // one unit is one pixel; the body is 6 wide, and stands LEFT from the left
// l lit, b body, d the side away from the light, r ring, m mouth, s sand, x failed, n needs you
const INK = ["l", "b", "d", "r", "m", "s", "x", "n"];
// Rows from the head's top on.
const MOUTH = {
  open: ["", ".mmmm.", ".mmmm.", "..mm.."], half: ["", "", ".mmmm."], shut: ["", "", "..mm.."], flat: ["", "", "", ".mmmm."],
  smile: ["", "", ".m..m.", "..mm.."], nod: ["", "", "", ".m..m.", "..mm.."], frown: ["", "", "..mm..", ".m..m."],
  call: ["", ".nnnn.", ".nnnn.", "..nn.."],
};

const blank = (): Grid => Array.from({ length: H }, () => Array.from({ length: W }, () => "."));
const onto = (g: Grid) => (left: number, y: number, row: string): void => [...row].forEach((c, i) => { const to = g[y]; if (to && c !== ".") to[left + i] = c; });
type Bits = [x: number, y: number, row: string][];
/** Gilb is under: a low heap, and sand that spurts from it. */
function heap(more: Bits = []): Grid {
  const g = blank(), lay = onto(g);
  lay(2, H - 1, "s.ssssss.s"); lay(6, H - 2, "sss");
  for (const [x, y, row] of more) lay(x, y, row);
  return g;
}
/** One frame: `up` is how far Gilb stands out of the sand, `bend` how far each row leans to the right, `more` is laid on top. */
function pose(up: number, mouth: keyof typeof MOUTH, bend: (row: number) => number = () => 0, more: Bits = []): Grid {
  const g = blank(), lay = onto(g);
  for (let r = 0; r < up; r++) {
    lay(LEFT + bend(r), H - up + r, r === 0 ? ".lbbb." : r > 4 && r % 2 ? "rrrrrr" : "bbbbbd");
    lay(LEFT + bend(r), H - up + r, MOUTH[mouth][r] ?? "");
  }
  lay(4, H - 2, "s"); lay(2, H - 1, "sss"); lay(11, H - 1, "s.s");
  for (const [x, y, row] of more) lay(x, y, row);
  return g;
}

const SPARK: Bits = [[7, 0, "nn"], [6, 1, "nnnn"], [4, 2, "n..nn..n"]], CROSS: Bits = [[1, 5, "x.x"], [2, 6, "x"], [1, 7, "x.x"]];
const over = (n: number) => (row: number): number => Math.max(0, n - Math.floor(row / 2));
const REST = pose(5, "shut"), STILL = pose(11, "shut"), SMILE = pose(11, "smile"), NOD = pose(10, "nod");
const CHEW = [pose(11, "half"), pose(12, "open", (row) => row < 4 ? 1 : 0, [[3, 13, "s"], [12, 11, "s"]]), pose(12, "open", undefined, [[2, 15, "s"], [13, 14, "s"], [12, 9, "s"]])];
const FRAMES: Record<Strips, Grid[]> = {
  rest: [REST],
  work: [...CHEW, ...CHEW, pose(11, "half"), ...Array.from({ length: 9 }, () => STILL)],
  needs: [pose(10, "open"), pose(14, "call"), pose(16, "call", undefined, SPARK), pose(15, "call", undefined, SPARK)],
  done: [SMILE, NOD, pose(12, "smile"), NOD, SMILE, pose(9, "smile"), pose(7, "shut"), REST],
  failed: [pose(11, "flat"), pose(11, "frown", over(1)), pose(10, "frown", over(2)), pose(9, "frown", over(3)), pose(9, "frown", over(3), CROSS)],
  peek: [blank(), pose(3, "shut"), REST, REST, REST, REST, pose(8, "shut"), STILL, pose(12, "smile"), SMILE],
  puff: [heap(), heap([[7, 17, "ss"]]), heap([[8, 14, "s"], [6, 15, "s"], [7, 16, "s.s"]]), heap([[9, 12, "s"], [7, 13, "s"], [5, 14, "s....s"], [8, 16, "s"]]),
    heap([[6, 11, "s...s"], [8, 13, "s"], [4, 14, "s......s"]]), heap([[5, 13, "s.....s"], [8, 15, "s"], [3, 16, "s........s"]]), heap([[4, 16, "s.......s"], [3, 18, "s.........s"]]), heap([[3, 19, "s.........s"]]), heap()],
};

/** A strip as one path for each ink. */
function paths(frames: Grid[]): { ink: string; d: string }[] {
  const d = new Map<string, string>();
  frames.forEach((g, f) => g.forEach((row, y) => {
    for (let x = 0, e = 0; x < W; x = e) {
      const c = row[x] ?? ".";
      for (e = x + 1; row[e] === c;) e++;
      if (c !== ".") d.set(c, (d.get(c) ?? "") + `M${f * W + x} ${y}h${e - x}v1h${x - e}z`);
    }
  }));
  return INK.flatMap((ink) => { const at = d.get(ink); return at ? [{ ink, d: at }] : []; });
}
const MOODS: Mood[] = ["rest", "work", "needs", "done", "failed"];
export const Strip = (p: { mood: Strips }) =>
  <svg class={"gilb-" + p.mood} width={FRAMES[p.mood].length * W} height={H} viewBox={`0 0 ${FRAMES[p.mood].length * W} ${H}`} shape-rendering="crispEdges">
    <For each={paths(FRAMES[p.mood])}>{(x) => <path class={"gk-" + x.ink} d={x.d} />}</For></svg>;

const SAYS: Record<Mood, string> = { rest: "Gilb is resting", work: "Gilb is working", needs: "Gilb needs you", done: "Gilb is done", failed: "Gilb hit a problem" };
const HIDE = 60_000, AGAIN = 3000, PUFF = 20_000, BUSY = 6000;  // ms: until Gilb goes under, again after a look, and between two spurts of sand (up to twice that), at rest and while mentat works
const GAP = 10, AWAY = 60;  // px to what stands beside Gilb, and how far a dive goes at least

interface Edge {
  mood: () => Mood;
  seat?: number;                       // px from the right end, where Gilb first sits
  left?: Element; right?: Element;     // what stands on the edge already: Gilb keeps between them
  hides?: (mood: Mood) => boolean;     // left alone in such a mood for HIDE, Gilb goes under. Pointing at the heap brings it up
  fits?: (room: boolean) => void;      // called when there is room for Gilb, or none any more
}
/** Puts Gilb on the top edge of any part of the page: `at` is an empty <div class="gilb" aria-hidden="true"> right before that part. */
export function gilbOn(at: HTMLElement, { mood, seat: wish = GAP, left, right, hides, fits }: Edge): void {
  let body!: HTMLElement, path!: HTMLElement;
  render(() => <><u ref={(e) => { path = e; }} /><i data-tip={SAYS[mood()]} onMouseDown={(e) => { e.preventDefault(); }} onClick={dive} onPointerEnter={() => { near = true; if (at.dataset.under !== undefined) raised = Date.now(); up(); }} onPointerLeave={() => { near = false; wait(AGAIN); }}>
    <b ref={(e) => { body = e; }}><For each={MOODS}>{(m) => <Strip mood={m} />}</For></b><Strip mood="puff" /></i></>, at);

  // Left alone, Gilb goes under, and now and then sand spurts there. A new mood or the mouse brings it up.
  let near = false, timer = 0, raised = 0;
  const up = (): void => { clearTimeout(timer); delete at.dataset.under; delete at.dataset.puff; };
  const puff = (): void => {
    delete at.dataset.puff;
    timer = window.setTimeout(() => { at.dataset.puff = ""; timer = window.setTimeout(puff, 1000); }, (untrack(mood) === "work" ? BUSY : PUFF) * (1 + Math.random()));
  };
  const wait = (ms: number): void => {
    clearTimeout(timer);
    if (hides?.(untrack(mood)) && !at.dataset.dive && !near) timer = window.setTimeout(() => { at.dataset.under = ""; puff(); }, ms);
  };
  watch(mood, (m) => { if (at.dataset.mood === m) return; at.dataset.mood = m; up(); wait(HIDE); });  // it comes again with the same mood while a run goes on

  // The first seat only ever moves away from a wider row of signs, so that Gilb doesn't hop back and forth with them.
  let first = wish, last = wish, seat = wish;
  const sit = (): void => {
    const edge = at.getBoundingClientRect();
    if (!edge.width) return;
    const moved = seat !== first;
    first = Math.max(first, right ? Math.ceil(edge.right - right.getBoundingClientRect().left) + GAP : 0);
    last = Math.floor(edge.right - (left?.getBoundingClientRect().right ?? edge.left)) - GAP - W;
    seat = moved ? Math.max(first, Math.min(seat, last)) : first;
    at.style.setProperty("--seat", seat + "px");
    at.classList.toggle("fits", last >= first);
    fits?.(last >= first);
  };
  const sizes = new ResizeObserver(sit);
  for (const e of [at, right, left]) if (e) sizes.observe(e);

  // A click: Gilb dives into the sand and comes up somewhere else on the edge. The way there is raised as it goes, and fades
  // once Gilb is up. Without motion it only changes places.
  const elsewhere = (): number => {
    const back = Math.max(0, seat - AWAY - first), far = Math.max(0, last - AWAY - seat), to = Math.random() * (back + far);
    if (!back && !far) return last - seat > seat - first ? last : first;
    return Math.round(to < back ? first + to : seat + AWAY + to - back);
  };
  const sink = (): Animation | undefined => body.getAnimations().find((a) => a instanceof CSSAnimation), dig = (): Animation | undefined => path.getAnimations({ subtree: true })[0];
  // Cut off halfway (the window got too narrow, motion was switched off), a part of the dive is over at once.
  const after = (a: Animation | undefined, next: () => void): void => { if (a) a.finished.then(next, next); else next(); };
  function dive(): void {
    if (at.dataset.dive || Date.now() - raised < 400) return;  // a tap on the heap only brings Gilb up
    const was = seat;
    delete at.dataset.path;
    up();
    at.dataset.dive = "down";
    after(sink(), () => {
      seat = elsewhere(); sit();
      const way = Math.abs(seat - was);
      at.dataset.to = seat > was ? "left" : "right";
      for (const [name, value] of [["from", Math.min(seat, was) + W / 2 + "px"], ["way", way + "px"], ["go", 200 + 2 * way + "ms"], ["bits", `steps(${Math.max(1, Math.round(way / 3))})`]]) path.style.setProperty("--" + name, value ?? "");
      at.dataset.dive = "go";
      after(dig(), () => {
        at.dataset.dive = "up";
        after(sink(), () => {
          delete at.dataset.dive;
          wait(HIDE);
          at.dataset.path = "fades";
          after(dig(), () => { if (!at.dataset.dive) delete at.dataset.path; });
        });
      });
    });
  }
}
