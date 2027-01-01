# JMP menus whose choices start other scripts

- `Include` puts the other script's nodes behind this one's: `Script.include` gives them letters and lines that go on after it, so `b.start` stays one button. Say a line with `Found.where`.
- A Reader never runs a script that is around it again (`within`), and a window's buttons keep what was around it then (`later`).
- Each script that a button starts gets the menu's texts and numbers as they are at that moment (`_start`), without those that another button or script sets.
- `mixes` looks for a password that shows only when two scripts are seen together. Every new way for a value to get from one script to another has to go through it (`given`).
- What `<<New Context` does to a plain name isn't told in JMP's guide for every case, so such a name is unknown on the other side.
- A script in a `.jmp` is one of a list in `library` (`jmp.scripts`, without the columns; an empty text stands for what couldn't be read) under its path, not its name, and is kept as `Name( script )`. How JMP writes a name with other signs than letters there isn't known, so it isn't found.
- Not followed: a function of the menu's that a started script calls, and `Clear Globals()` before a script is started.
