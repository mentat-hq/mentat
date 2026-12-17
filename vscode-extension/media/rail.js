// Turn rail worm shaping, shared by the chat panel (inlined) and the Settings tab preview.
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
