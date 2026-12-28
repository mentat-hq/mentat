// Files on the left, a click opens one, a line is typed.
export const files = { "cart.py": "from checkout import total\n\nitems = []\n", "prices.py": "SOCKS = 9_50\nSHIRT = 24_00\n", "README.md": "# Shop\n" };

export async function play({ run, press, key, type, sleep }) {
  await press("#left button", "Files");
  await sleep(900);
  await press("#left .t-rows .row", "checkout.py");
  await sleep(1100);
  await run(`(() => { const line = [...document.querySelectorAll("#fileView .cm-line")].find((x) => x.textContent.startsWith("SHIPPING"));
    getSelection().selectAllChildren(line); getSelection().collapseToEnd(); })()`);
  await sleep(300);
  await key("Enter");
  await type("GIFT_WRAP = 2_50");
  await sleep(2200);
}
