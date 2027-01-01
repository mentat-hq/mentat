// A drawn pointer for the films that drag: Chromium's own mouse lands beside its target while it films, so the page gets the same events by script.
import { until } from "./page_browser.mjs";

export async function pointer({ run, sleep }) {
  await run(`(() => { const p = document.createElement("div"); p.id = "filmPointer"; p.popover = "manual";
    p.style.cssText = "position:fixed;inset:auto;left:0;top:0;margin:0;padding:0;border:0;background:none;overflow:visible;pointer-events:none;opacity:0;transition:opacity .2s";
    p.innerHTML = '<svg width="22" height="28" viewBox="0 0 22 28" style="display:block"><path d="M2 2v19l5-4.6 3.3 7.6 3.6-1.6-3.3-7.4h6.9z" fill="#fff" stroke="#111" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    document.body.append(p); p.showPopover(); window.__at = [760, 600]; window.__down = null;
    const fire = (type, over, buttons) => { const [x, y] = __at, kind = type.startsWith("pointer") ? PointerEvent : MouseEvent;
      over?.dispatchEvent(new kind(type, { bubbles: !/enter|leave/.test(type), cancelable: true, composed: true, view: window, clientX: x, clientY: y, pointerId: 1, isPrimary: true, pointerType: "mouse", button: type.endsWith("move") ? -1 : 0, buttons })); };
    let was = null;
    window.__move = (x, y, ms) => new Promise((done) => { const [fx, fy] = __at, t0 = performance.now(); p.style.opacity = 1;
      const step = () => { const t = Math.min(1, (performance.now() - t0) / ms), e = t < .5 ? 2 * t * t : 1 - 2 * (1 - t) ** 2; __at = [fx + (x - fx) * e, fy + (y - fy) * e];
        p.style.transform = "translate(" + __at[0] + "px," + __at[1] + "px)"; const over = document.elementFromPoint(...__at);
        if (over !== was) { fire("pointerout", was, 0); for (let n = was; n && !n.contains(over); n = n.parentElement) fire("pointerleave", n, 0); fire("pointerover", over, 0); for (let n = over; n && !n.contains(was); n = n.parentElement) fire("pointerenter", n, 0); was = over; }
        fire("pointermove", __down ?? over, __down ? 1 : 0); t < 1 ? requestAnimationFrame(step) : done(); }; step(); });
    window.__press = () => { __down = document.elementFromPoint(...__at); fire("pointerdown", __down, 1); fire("mousedown", __down, 1); };
    window.__release = (click) => { const over = document.elementFromPoint(...__at); fire("pointerup", __down ?? over, 0); fire("mouseup", over, 0); __down = null; if (click) over?.closest("button, a, [role=button], .row, [data-col]")?.click(); };
  })()`);
  const spot = (sel, text = "", at = [0.5, 0.5]) => until(`${sel} ${text}`, () => run(`(() => { const e = [...document.querySelectorAll(${JSON.stringify(sel)})].find((x) => x.checkVisibility() && (x.innerText + (x.ariaLabel || "")).includes(${JSON.stringify(text)}));
    if (!e) return null; const r = e.getBoundingClientRect(); return [r.left + r.width * ${at[0]}, r.top + r.height * ${at[1]}]; })()`));
  const go = async (sel, text, ms = 550, at) => { const [x, y] = await spot(sel, text, at); await run(`__move(${x}, ${y}, ${ms})`); };
  const click = async (sel, text, ms, at) => { await go(sel, text, ms, at); await sleep(120); await run("__press()"); await sleep(70); await run("__release(true)"); };
  const drag = async (from, to, text = "", at) => { await go(from, text); await sleep(150); await run("__press()"); await go(to, "", 800, at); await sleep(550); await run("__release(false)"); };
  const hide = () => run('document.querySelector("#filmPointer").style.opacity = 0');
  return { go, click, drag, hide };
}
