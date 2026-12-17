// Turn rail shaping (worm and dots), shared by the chat panel (inlined) and the Settings tab preview.
// Segments widen, brighten and wiggle toward the newest turn.
function shapeWorm(dots) {
  const nd = dots.length;
  for (let i = 0; i < nd; i++) {
    const t = nd > 1 ? i / (nd - 1) : 1;
    dots[i].style.setProperty("--w", (3 + t * 5).toFixed(1) + "px");
    dots[i].style.setProperty("--o", (0.35 + t * 0.45).toFixed(2));
    dots[i].style.setProperty("--dx", (Math.sin(i * 0.65) * 1.8).toFixed(2) + "px");
  }
}

// Dots style: older turns (the top 40%) fade and stretch into thin dashes, newer turns are round dots
// (the Antigravity look). Short chats (under 8 dots) stay all round. Widths stay even (4 or 6px) so every
// dot sits on whole pixels in the 12px rail column: an odd width lands on a half pixel and looks off-centre.
function shapeDots(dots) {
  const nd = dots.length;
  for (let i = 0; i < nd; i++) {
    const t = nd > 1 ? i / (nd - 1) : 1;
    const k = nd >= 8 && t < 0.4 ? (0.4 - t) / 0.4 : 0;  // 1 = oldest, 0 = round
    dots[i].style.setProperty("--dw", (k > 0.2 ? 4 : 6) + "px");
    dots[i].style.setProperty("--dh", Math.round(6 + 5 * k) + "px");
    dots[i].style.setProperty("--o", (0.2 + 0.3 * t).toFixed(2));
  }
}
