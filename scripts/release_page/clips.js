// A clip starts once it is seen, never where the system asks for less motion.
const still = matchMedia("(prefers-reduced-motion: reduce)");
const seen = new IntersectionObserver((entries) => {
  for (const e of entries)
    if (e.isIntersecting && !still.matches) {
      e.target.play().catch(() => {});
      seen.unobserve(e.target);
    }
}, { threshold: 0.6 });
for (const v of document.querySelectorAll("video")) seen.observe(v);
