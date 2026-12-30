// The film of a new feature, in What's new (News.tsx): a still picture with its length, which plays once at a click and moves
// by nothing else. It comes with mentat (updates.py `film`), so it needs no internet.
import type { JSX } from "@solidjs/web";
import { createSignal, flush, onSettled, Show } from "solid-js";
import { ask } from "./host";

const LEAST = 110, GAP = 16;  // px: below that height nobody could see what it shows
interface Clip { clip: string; still: string }

/** Its place is as high as `main` has room for below the words. room: false takes it away, to measure them. */
export function fitFilm(main: HTMLElement, room: boolean): void {
  const film = main.querySelector<HTMLElement>(".nw-film");
  if (!film) return;
  film.hidden = true;
  if (!room) return;
  const last = [...main.children].filter((el) => el !== film && !el.matches(".nw-said")).at(-1), pad = getComputedStyle(main);
  const wide = main.clientWidth - parseFloat(pad.paddingLeft) - parseFloat(pad.paddingRight);
  const high = Math.min(main.getBoundingClientRect().bottom - parseFloat(pad.paddingBottom) - (last?.getBoundingClientRect().bottom ?? 0) - GAP, wide * 9 / 16);
  film.style.width = Math.floor(high * 16 / 9) + "px";
  film.hidden = high < LEAST;
}

export const Film = (p: { topic: string; seconds: number; ready: () => void }): JSX.Element => {
  let video: HTMLVideoElement | undefined;
  const [got, setGot] = createSignal<Clip | null>(null), [gone, setGone] = createSignal(false), [plays, setPlays] = createSignal(false);
  const now = (on: boolean): void => { setPlays(on); flush(); };
  onSettled(() => {
    let here = true;
    void ask<{ film: Clip | null }>({ type: "news", film: p.topic }).then(({ film }) => {
      if (!here) return;
      if (film) setGot(film); else setGone(true);
      flush();
    });
    queueMicrotask(() => { if (here) p.ready(); });
    return () => { here = false; };
  });
  const press = (): void => {
    if (!video || !got()) return;
    if (video.paused) void video.play().catch(() => now(false)); else video.pause();
  };
  return <Show when={!gone()}><button class="nw-film" hidden aria-keyshortcuts="Space" aria-label={plays() ? "Pause the film" : `Play the film, ${p.seconds} seconds`} onClick={press}>
    <video ref={(el) => { video = el; }} muted playsinline preload="auto" tabindex="-1" aria-hidden="true" poster={got()?.still} src={got()?.clip} onPlay={() => now(true)} onPause={() => now(false)} />
    <Show when={!plays()}><span class="nw-play"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5.6 3.6v8.8L12.4 8z" /></svg>0:{String(p.seconds).padStart(2, "0")}</span></Show></button></Show>;
};
