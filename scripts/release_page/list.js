// The search of "All versions". Every line of the notes is in the page itself, so nothing that you type is sent anywhere.
const box = document.querySelector("#q"), none = document.querySelector("#none"), low = (t) => t.toLowerCase();
const rows = [...document.querySelectorAll(".month a")].map((a) => {
  const title = a.querySelector("em"), month = a.closest(".month").querySelector("h2").textContent;
  return { a, el: title, title: title.textContent, lines: JSON.parse(a.dataset.lines), head: `${month} ${a.querySelector("time").textContent} ${a.querySelector("span").textContent}` };
});
function paint(el, text, word) {
  el.textContent = "";
  let at = 0;
  for (let k; word && (k = low(text).indexOf(word, at)) >= 0; at = k + word.length) {
    const mark = document.createElement("mark");
    mark.textContent = text.slice(k, k + word.length);
    el.append(text.slice(at, k), mark);
  }
  el.append(text.slice(at));
}
function search() {
  const word = low(box.value.trim());
  let found = 0;
  for (const r of rows) {
    const line = [r.title, ...r.lines].find((t) => low(t).includes(word));
    r.a.hidden = !(line !== undefined || low(r.head).includes(word));
    found += !r.a.hidden;
    paint(r.el, word && line ? line : r.title, word);
  }
  for (const m of document.querySelectorAll(".month")) m.hidden = !m.querySelector("a:not([hidden])");
  none.textContent = found ? "" : "Nothing found";
}
box.parentElement.hidden = false;
box.addEventListener("input", search);
box.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  box.value = "";
  search();
});
addEventListener("pageshow", () => box.value && search()); // back from a release: the browser kept it
