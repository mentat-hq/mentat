// What VS Code gives the panel, on mentat's own page: the left side, the menus and pickers, files and changes, notices. It loads
// before the panel (page/host.js, then this, then views.js) and draws into places of its own beside the panel's.
import { mountDialogs } from "./Dialogs";
import { mountFiles } from "./Files";
import { mountLeft } from "./Left";
import { mountMenus } from "./menus";
import { mountStarting } from "./starting";

for (const mount of [mountDialogs, mountFiles, mountMenus, mountLeft, mountStarting]) mount();
