# mentat on your phone

Run VS Code in the browser on the machine where mentat lives, and open it from your phone
over Tailscale. Everything still runs on that machine; the phone is only a screen.

## What you need

- Linux with systemd (user services), VS Code (`code`), Node.js 18+, Python 3.
- Tailscale on the machine and on your phone, signed in to the same tailnet, with
  [HTTPS certificates](https://tailscale.com/kb/1153/enabling-https) turned on for the tailnet.
  VS Code in a browser only works over HTTPS, so plain `http://<tailscale-ip>` will not do.

## Set up

```bash
scripts/phone/setup.sh install
```

It prints the phone address, for example `https://your-pc.tailXXXX.ts.net:8765/`. If Tailscale asks
for root, run the `sudo tailscale serve ...` line it prints once (or
`sudo tailscale set --operator=$USER` once, then run the script again).

On the phone, the first time: tap **Restricted Mode** > **Manage** > **Trust Parent**. The trusted
list lives in the phone's browser, so this is once per phone.

The page keeps its own copy of the mentat extension. `mentat update` updates that one too
(`mentat update --ext-only` if mentat itself is already up to date). Reload the page afterwards if it's open.

Settings, all optional: `MENTAT_PHONE_LOGIN` (who may come in, default your own tailnet login),
`MENTAT_PHONE_HTTPS_PORT` (8765), `MENTAT_PHONE_LOCAL_PORT` (8766), `MENTAT_PHONE_FOLDER` (this
repo), `MENTAT_PHONE_MEMORY` (3G).

New machine? The page has nothing to copy: run the setup there again. The rest of a lost machine is in
[If this machine is lost](maintainers.md#if-this-machine-is-lost).

## How it is kept private

```
phone --(tailnet, HTTPS)--> Tailscale Serve :8765 --> auth gate 127.0.0.1:8766 --> VS Code web (unix socket)
```

- **Tailscale Serve, never Funnel.** Serve is reachable only from your tailnet. Funnel would put a
  full VS Code (a shell on your machine) on the internet.
- **The auth gate** (`scripts/phone/authproxy.mjs`) lets a request through only when Tailscale
  Serve says it comes from `MENTAT_PHONE_LOGIN`. Anything else gets 403, WebSockets included.
  The connection must be opened by root, as Tailscale's are, and come from another device, so the page
  doesn't open on the machine itself. A WebSocket must come from the page itself, not from another site.
  After `git pull`, run `setup.sh install` again to get a newer gate.
- **VS Code web listens on no port**, only on a socket in a folder only you can read, so it runs
  without a connection token.
- If other people share your tailnet, they are refused by the gate. Tagged devices carry no
  login and are refused too.

## Stop

```bash
scripts/phone/setup.sh status
scripts/phone/setup.sh uninstall
```

## Limits

- On a phone held upright, VS Code keeps room for its editor, so mentat's panel is only about
  170px wide. Turning the phone sideways or using the browser's "Desktop site" gives it more room.
  Chrome's **Add to Home screen** removes the address bar.
- It uses its own VS Code profile (theme Default Dark Modern, Copilot off); your desktop settings
  are not copied.
- The services stop if you log out of the machine (screen lock is fine), unless you enable
  lingering with `loginctl enable-linger`.
