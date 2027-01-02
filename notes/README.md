# Release notes, one file per change

A pull request that a user of mentat would notice adds `notes/<topic>.md`, or edits the one of the same feature.
Start it with `python3 scripts/release_notes.py new <topic> "What a user sees"`. The release puts them together by itself.

    kind: new
    where: update-back

    Settings can go back to the mentat before
    Your chats and settings stay as they are.
    - At most 3 bullets, for what people should know.

- **kind:** `new`, `better`, `fixed`, `know` (something to look out for) or `security`.
- **Title:** what the user can do now, in plain words, at most 90 characters, no sign at its end. Then at most one line of text.
- **where:** an id from `src/mentat/capabilities.json`, needed for `new`. What's new inside mentat then has a button that shows that
  place if it is one control (`PLACES`), or copies the `mentat ...` command that the text names. `ui/src/app/places.ts` says how; an id that it doesn't know goes there too.
- **spot:** the exact control that the button shows, an id from `SPOTS` in `ui/src/app/places.ts`, where `where` is a whole area
  (the terminal, the files). A new control gets a row there, and a note for it in `scripts/uicheck/recipes/whats-new-spots.json`. Nothing exact to show? Leave it
  out: the note has no button then. Two notes of one release can't show the same control. A changed `where` or `spot` isn't news.
- **Only in the terminal?** Say so in the title: "the terminal chat" is `mentat` in the user's own terminal, "mentat's terminal" is
  the one beside the chat on the page. The first `mentat ...` command in a new note runs as it is written: people copy it.
- **Optional lines:** `top: yes` for a highlight, at most 3 per release.
  `ready: no` while the feature is unfinished: the last pull request takes it out. `covers: 1414 1415` for earlier pull requests.
- **A film for a highlight:** `scripts/uicheck/films/<topic>.mjs` says what happens on mentat's page, in at most 12 seconds. Try it
  with `node scripts/uicheck/film.mjs <topic> /tmp/film`. The release films it for the web page, and the newest three come with mentat. Without one only the words show.
  New words in a highlight are filmed again, so check that its film still fits.
- **security:** only the kind, no text, a new file each time, and a name that gives nothing away. The release says one
  fixed sentence. What users see differently, such as a new question, is a note of its own that doesn't say why.
- **Nothing to notice** (a refactor, a test)? Add the label `no-note`. Changes outside `src/mentat/`, `ui/src/` and the
  install scripts need neither.
- Files stay after the release. New words in one bring the whole note into the next release again, so correct typos before it.
