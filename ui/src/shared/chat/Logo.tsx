/** The logo's shapes, for an svg with viewBox 0 0 24 24: the logo itself, whose tails trim to < and > around a slash while
 *  it plays, and a still </> it fades from with reduced motion. panel.css has the plays (data-play on the svg). */
export const LogoShapes = () => <>
  <g class="lg-turn"><g transform="rotate(-45 12 12)"><path class="lg-a" d="M22 7 H10 Q7 7 7 10 V17" /><path class="lg-b" d="M2 17 H14 Q17 17 17 14 V7" /></g><path class="lg-slash" pathLength="1" d="M14 4.5 10 19.5" /></g>
  <g class="lg-code"><g transform="rotate(-45 12 12)" stroke-dasharray="0 7.4 14 40"><path transform="translate(-2.1 -2.1)" d="M22 7 H10 Q7 7 7 10 V17" /><path transform="translate(2.1 2.1)" d="M2 17 H14 Q17 17 17 14 V7" /></g><path d="M14 4.5 10 19.5" /></g>
</>;
