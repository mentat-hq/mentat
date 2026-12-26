# Plan: the demo in the panel, and its tour

**Next issue:** #741, the first message typed in for the person in the VS Code panel. It is built and waits for the extension UI slot.

**Goal (the person, Dec 23 2026):** mentat "is always able to finish the example but nothing outside that". So the demo is real work:
a small shop with three reported bugs, shown as it really runs.

**On main:** the shop, `mentat demo --check` and `--test`, the first message and the tour in the terminal (#744, #748, #753, #846, #961).

## Slices
1. S, extension UI, built and its picture approved: the panel opens with the demo's message in the box. It is never sent for the
   person, never replaces their own words, and is used up by the first real message. Left: put it on the latest main, then the maintainer's PC with `--my-profile`.
2. S, extension UI, picture first: `mentat demo --check` from the panel. The `demo` row in `capabilities.json` then loses its exemption.
3. M, extension UI, picture approved Dec 23, waits for the runs below: the tour in the panel. The chat is the tour: three messages
   typed one at a time, the person presses Enter, mentat checks the shop and shows "2 of 3 fixed". Python owns the steps, so the
   terminal and the panel share them. Its parts are neutral, since mode colours now sit only on the switch and the input box.

## The test that decides slice 3
20 runs of `mentat demo --test` with qwen3.8:27b-q3. The bar is in `bench/ladder/demo-tour.py`, written before any run. "Stop" ends
slice 3, "fix first" files the commonest failure, "build it" files slice 3. The score that `mentat demo` quotes is updated either way.
