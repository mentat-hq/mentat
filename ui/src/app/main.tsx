// What VS Code gives the panel, on mentat's own page: the left side, the menus and pickers, files and changes, notices. It loads
// before the panel (page/host.js, then this, then views.js) and draws into places of its own beside the panel's.
import { mountDialogs } from "./Dialogs";
import { mountDrop } from "./Drop";
import { mountEditor } from "./Editor";
import { mountFiles } from "./Files";
import { mountKeys } from "./keys";
import { mountLeft } from "./Left";
import { mountMenus } from "./menus";
import { mountNews } from "./News";
import { mountStarting } from "./starting";
import { mountTerminal } from "./Terminal";

for (const mount of [mountKeys, mountDialogs, mountFiles, mountEditor, mountTerminal, mountMenus, mountLeft, mountNews, mountDrop, mountStarting]) mount();
