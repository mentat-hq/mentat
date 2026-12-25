import { post } from "./host";
import { s } from "./store";

// The desktop's own notification, silent, while the person is in another program. The extension decides that; the page shows
// it, because the page always runs on the person's computer, also when mentat works over SSH or in WSL.

// On Windows nothing shows (VS Code 1.151.1): Electron names the notification after the page's address, which is longer than
// the 64 characters Windows allows, and the page isn't told.

let shown: Notification | null = null;

/** ended: it says that a run is over, which is no news when a queued message goes on with the next one. */
export function notify(title: string, body: string, ended: boolean): void {
  if (ended && (s.busy || s.queuedTasks.some((t) => t.sent))) return;
  seen();
  try {
    if (Notification.permission !== "granted") return;  // VS Code grants it, a browser doesn't
    shown = new Notification(title, { body, silent: true });
    shown.onclick = () => { window.focus(); post({ type: "show_chat" }); };
  } catch { /* a browser on a phone has no such notifications: the badge and VS Code's own message stay */ }
}

/** The person is back at the chat, a question went by, or something newer is to be said. */
export function seen(): void { shown?.close(); shown = null; }
