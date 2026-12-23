// Proposal mockup (meaning.json): draws the reading and the pick over the real panel. Example data, in the words
// meaning.py uses for each option (name, detail).
(() => {
  const card = () => document.querySelector("#log .ask-card");
  const row = ([t, d], i) => '<button><span class="n">' + (i + 1) + '</span><span class="t">' + t + (d ? '<span class="d">' + d + "</span>" : "") + "</span></button>";
  const draw = (opts) => { card().querySelector(".mn-opts").innerHTML = [...opts, ["Something else", ""]].map(row).join(""); };
  const two = [["PR 127: Fix the dots rail", "fix/rail-dots"], ["Uncommitted changes", "docs/evolution/roadmap.md"]];
  const answered = (html) => { card().querySelector(".mn-opts").innerHTML = html; card().querySelector(".card-actions").style.display = "none"; };
  window.__meaning = {
    pick() {
      document.body.classList.add("mn-asking");  // asked before any job starts: no job line yet
      card().querySelector(".ask-label").textContent = "Which one?";
      card().querySelector(".ask-q").innerHTML = "<p>“merge this change” fits more than one thing here.</p>";
      card().querySelector(".card-actions").style.display = "none";
      const o = document.createElement("div");
      o.className = "mn-opts";
      card().querySelector(".ask-q").after(o);
      draw(two);
    },
    four() {
      draw([...two, ["claude/recovered-ui-mockups-active-turn-card", "branch"],
        ["PR 131: Shorter pull request text, with the checks that ran and what is still open", "mentat/short-pr-text"]]);
    },
    other() {
      draw(two);
      card().querySelector(".mn-opts").lastChild.remove();
      card().querySelector(".card-actions").style.display = "";
      card().querySelector(".ask-input").placeholder = "What should I merge?";
    },
    stopped() { document.body.classList.add("mn-over"); answered('<span class="mn-done off">Nothing started</span>'); },
    read() {
      document.body.classList.add("mn-over");
      answered('<span class="mn-done">✓ Uncommitted changes</span>');
      document.body.classList.remove("mn-asking");
      const a = document.querySelector("#log .ack");
      a.closest(".msg").before(card());  // asked and answered first, then the job
      a.innerHTML = '<p><span class="mn-read">Taking this as: <b>merge the roadmap doc into main</b></span></p>';
    },
  };
})();
