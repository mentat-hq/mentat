// The recipe step {"mouse": "#a", "times": 2} or {"mouse": "#a", "to": "#b"}, for both runners: a real mouse, from the
// middle of one box to the middle of another. With "hold": true the button stays down there; {"mouse": "#c", "held": true} goes on from it. Selecting text needs it: element.click() selects nothing.
// Don't start a drag on text that is already selected: that moves the text, and a headless VS Code crashes on it.
export async function mouseStep(cdp, from, to, { times = 1, hold = false, held = false } = {}) {
  const at = (r) => ({ x: r.left + r.width / 2, y: r.top + r.height / 2 });
  const send = (type, p, more) => cdp("Input.dispatchMouseEvent", { type, ...p, button: "left", ...more });
  if (held) {
    await send("mouseMoved", at(to), { buttons: 1 });
    if (!hold) await send("mouseReleased", at(to), { clickCount: 1 });
    return;
  }
  await send("mouseMoved", at(from), { button: "none" });
  for (let n = 1; n <= times; n++) {
    await send("mousePressed", at(from), { clickCount: n });
    if (to !== from) for (const p of [at(from), at(to)]) await send("mouseMoved", p, { buttons: 1 });
    if (!hold) await send("mouseReleased", at(to), { clickCount: n });
  }
}
