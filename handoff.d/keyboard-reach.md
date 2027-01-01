# Keyboard and screen reader (Jan 1 2027, Claude)
Done: eight faults of the page. An answered card hands the keyboard to the message box, the mode popovers take it and give
it back, file links and pasted pictures are reached with Tab, and the answer field, queue buttons, turn dots, picture
button and failed saves say what they are. Recipes: keyboard-reach, button-names, save-fails-aloud (each failed before).
Next: run those three once on the maintainer's PC (`node scripts/uicheck/run.mjs`, headless), then delete this file.
Not done, same kind: a picture in a sent message opens by mouse only (Message.tsx), and removing a queued message or a
picture with a key still leaves the keyboard on nothing. No real screen reader was tried.
