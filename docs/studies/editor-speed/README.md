# Does mentat need a native editor? Not for typing speed

mentat's page uses CodeMirror 6, an editor that runs in a browser window. Before building on it, we asked whether a native editor
would feel faster. On one Linux PC, bare CodeMirror showed a typed letter within one screen frame of Zed, Sublime Text and VS Code,
in two separate tests. So we stay in the page.

This is a record of our own decision, not a ranking. We tested a part we already use, on one computer, on December 27, 2026.
It measures bare CodeMirror, **not mentat's finished editor**.

## What we measured

Time from a key press until the letter shows, in a Python file of 5,000 lines. "Slow keys" is the 95th percentile: 19 of 20 keys were
at least that fast. Each cell holds three rounds, in milliseconds.

| Editor | Middle value | Slow keys | Slow keys in the first test |
| --- | --- | --- | --- |
| CodeMirror 6 in Chromium 156 | 11.3, 10.7, 10.9 | 13.4, 13.0, 13.0 | 12.5, 13.7, 13.4 |
| Sublime Text, build 4215 | 11.3, 11.6, 11.6 | 13.7, 14.0, 13.6 | 14.2, 13.7, 15.7 |
| Sublime Text with OpenGL on | 13.6, 15.2, 13.9 | 16.8, 21.0, 17.5 | not tested |
| VS Code 1.151.1 | 14.7, 13.4, 13.4 | 25.0, 16.7, 15.8 | 16.2, 16.4, 15.4 |
| Zed 1.33.0 | 16.5, 16.9, 16.9 | 23.2, 23.3, 23.3 | 22.8, 22.8, 22.5 |

The first test decided the question. The second one, with 100 keys per round, closed gaps we found in the first: every editor now typed
on an empty line, with completion off.

A 60 Hz screen draws a new frame every 16.7 ms, and all of these are closer together than that. **Don't read an order into this table.**
The gap between CodeMirror and Sublime is about as small as one step of our measuring. Zed was a few milliseconds behind in every round,
but it ran in a way it normally doesn't (see the limits).

## Very long files

In the first test CodeMirror, Sublime and VS Code were as quick with 750,000 lines as with 5,000 (slow keys at 12.5 to 16.2 ms).
Zed was not, so the second test looked at Zed alone, with one key every 3 seconds, 30 keys per file:

| File in Zed 1.33.0 | Middle value | Slow keys |
| --- | --- | --- |
| Python, 5,000 lines | 23 ms | 24 ms |
| Python, 100,000 lines | 115 ms | 127 ms |
| Python, 750,000 lines | 809 ms | 850 ms |
| The same, after waiting 75 seconds | 810 ms | 840 ms |
| The same 750,000 lines as plain text | 23 ms | 24 ms |

So on this PC the delay came with long files that Zed reads as Python, not with long files as such. We didn't look for the reason
inside Zed. We generated the files for this test, and few real Python files are that long.

## The rule we wrote down first

- Stay in the page if CodeMirror's slow keys are within one frame of the faster of Zed and Sublime, in at least 2 of 3 rounds.
- Plan a native editor only if CodeMirror is more than two frames behind and above 50 ms in all three rounds, and a laptop shows the same.
- Otherwise fix the page for up to 5 working days and test again.

CodeMirror was within one frame in 3 of 3 rounds, in both tests.

**Where we left our own rule:** it also says "no decision" if an editor draws without the graphics card. Sublime does that by
[default on Linux](https://www.sublimetext.com/blog/articles/hardware-accelerated-rendering). We decided anyway, because CodeMirror's
slow keys (13.7 ms at most) are shorter than one frame, so even an editor that needs no time at all would be less than one frame ahead.
The second test then ran Sublime with the graphics card too, and it was not faster.

**What we changed on the way:**

- 37 minutes before the first full run we loosened that same line. Until then, a loaded software drawing library also meant
  "no decision", and Zed loads one. In the second test Zed's own log says
  `Selected GPU adapter: "NVIDIA GeForce RTX 4060 Ti" (Vulkan)`.
- After a short trial and before the first full run, we made the watched area smaller, because one look at the screen took over 2 ms, and
  moved it left, because Sublime's first two letters fell outside it. The change is the same for all.
- We planned the second test after seeing the first one's results. It could not have changed the rule, only shown that we were wrong.

## How

- One extra window (Xwayland, 1280 by 800) holds one editor at a time. A script presses keys and watches the pixels around the line.
- Each start uses an empty profile. Cursor blinking is off, and so are extensions, language servers and AI features.
- The first ten keys of each run don't count, except in the 30-key runs. In the small file only Zed's picture sometimes changed by itself.
  The first test left those keys out (9 to 14 of 200 per round), the second one counted them (4 to 9 of 100).
- PC: 24 processor threads, NVIDIA RTX 4060 Ti (driver 595.112.07), 60 Hz, Linux with a Wayland desktop.

To repeat it, put Zed and Sublime next to the scripts, build the CodeMirror page once, and start the test:

```
cd cm && npm install --no-save \
  codemirror@6.0.2 @codemirror/view@6.44.5 @codemirror/state@6.7.6 @codemirror/commands@6.11.2 @codemirror/language@6.13.1 \
  @codemirror/search@6.7.3 @codemirror/autocomplete@6.20.4 @codemirror/lang-python@6.2.1 @replit/codemirror-vim@6.4.0 esbuild@0.28.2
npx esbuild a.js --bundle --minify --outfile=a.min.js && cd ..
uv run --with python-xlib --with numpy --with pillow python repeat.py
```

[race.py](race.py) is the first test and [repeat.py](repeat.py) the second. [results.json](results.json) and
[results-repeat.json](results-repeat.json) hold their results. `cm/` holds the source of the CodeMirror page. The first test used
`cm/first-run.js`, which has completion while typing on, so running `race.py` now doesn't reproduce it exactly.

## Limits

- **Zed was not at home.** It normally talks to Wayland directly. Here it ran through X11 inside Wayland. So this test can't show that Zed
  is slower on a normal desktop.
- **The first test used different lines.** CodeMirror typed at the end of a comment, where completion never starts, the others on an empty
  line. The second test fixed that, and CodeMirror's numbers stayed the same.
- **Things we can't explain.** The first 3 keys in Zed's long Python files took about half as long as the rest. In the small file Zed's middle value was
  23 ms with a key every 3 seconds, and 17 ms with fast typing.
- **Two short touches.** Someone touched the mouse or keyboard twice during Zed's long-file runs. The untouched run after 75 seconds gave
  the same result.
- **Bare against full.** The other three are complete editors. mentat's own editor does more than bare CodeMirror and still has to be tested.
- **Not eye time.** The desktop's last step to the screen is missing, for all alike.
- **Partly our own script.** CodeMirror needed 10.6 ms on a machine without a graphics card too, so a good part of the 11 ms is probably
  the way we measure. Keys came into an editor with nothing else to do.
- **One computer.** No laptop, Windows or Mac yet. The small window may help editors that draw without the graphics card.
- **No memory numbers.** Our script can miss parts of a browser's memory, so we don't publish them.
