// Auth proxy for mentat-web: Tailscale Serve -> this (127.0.0.1:8766) -> serve-web (unix socket).
// Lets a request through only when Tailscale Serve says it comes from ALLOW_LOGIN, on another device. Serve's own
// connections are root's (PEER_UID: another user, for the tests).
import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import os from 'node:os';
const ALLOW = process.env.ALLOW_LOGIN, SOCK = process.env.SOCK, PORT = +(process.env.PORT || 8766);
if (!ALLOW || !SOCK) { console.error('ALLOW_LOGIN and SOCK are required'); process.exit(1); }
const PEER = process.env.PEER_UID || '0';
/** Whether the other end of this connection belongs to PEER, by Linux's own table. An end that is already closed shows up
 * there as root's: hence "01" (established) and an inode. */
function trusted(sock) {
  if (!sock.remotePort) return false;
  const hex = (port) => `0100007F:${port.toString(16).toUpperCase().padStart(4, '0')}`;
  const ends = [hex(sock.remotePort), hex(sock.localPort), '01'].join(' ');
  for (let tries = 0; tries < 3; tries++) {  // a row can be missed while the table changes
    let rows = [];
    try { rows = fs.readFileSync('/proc/net/tcp', 'utf8').split('\n'); } catch {}
    const row = rows.map((r) => r.trim().split(/\s+/)).find((r) => r.slice(1, 4).join(' ') === ends);
    if (row) return row[7] === PEER && row[9] !== '0';
  }
  return false;
}
/** Only other devices come in. */
function elsewhere(ip) {
  return Boolean(ip) && !Object.values(os.networkInterfaces()).flat().some((a) => a.address === ip);
}
function ok(req) {
  const h = req.headers;
  return h['tailscale-user-login'] === ALLOW && elsewhere(h['x-forwarded-for']) && (req.socket.trusted ||= trusted(req.socket));
}
/** A WebSocket comes from the page itself. */
function sameSite(h) {
  try { return !h.origin || new URL(h.origin).host === h['x-forwarded-host']; } catch { return false; }
}
const server = http.createServer((req, res) => {
  if (!ok(req)) { res.writeHead(403, { 'content-type': 'text/plain' }); res.end('Forbidden\n'); return; }
  const up = http.request({ socketPath: SOCK, method: req.method, path: req.url, headers: req.headers }, (r) => {
    res.writeHead(r.statusCode, r.headers); r.pipe(res);
  });
  up.on('error', () => { if (!res.headersSent) res.writeHead(502); res.end(); });
  req.pipe(up);
});
server.on('upgrade', (req, sock, head) => {
  if (!ok(req) || !sameSite(req.headers)) { sock.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n'); return; }
  const up = net.connect(SOCK, () => {
    let s = `${req.method} ${req.url} HTTP/1.1\r\n`;
    for (let i = 0; i < req.rawHeaders.length; i += 2) s += `${req.rawHeaders[i]}: ${req.rawHeaders[i + 1]}\r\n`;
    up.write(s + '\r\n'); if (head && head.length) up.write(head);
    up.pipe(sock); sock.pipe(up);
  });
  up.on('error', () => sock.destroy()); sock.on('error', () => up.destroy());
});
server.listen(PORT, '127.0.0.1');
