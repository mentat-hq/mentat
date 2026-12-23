# The panel's move to Solid (Dec 23 2026, Claude)
One pull request for the whole move (the person, Dec 23). Base of the port: main at eca1058.
Done: the pages load compiled TSX views (`ui/`, docs/code-map.md), checked in a real VS Code. Nothing on screen has moved yet.
How: `src/panel/main.tsx` starts the chat and worker pages, `src/settings/main.tsx` Settings. Every `.tsx` directly in those two
folders is an entry (`window.mentatViews.<file>`); folders below them are not. HTML and CSS stay as they are; views
render into today's containers by id. Old files stay as reference until the last commit deletes them.
Lanes: one thread each, own files, own branch. Only the integrator edits `src/panel/{host,store,events,testhook}.ts` and
`main.tsx` and commits `views.js`, always rebuilt (`node ui/build.mjs`), never merged.
Next: the spine (store, host, events, test hook), done when `short-reply` and `reply-streams` pass.
