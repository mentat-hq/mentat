// Auth proxy for mentat-web: Tailscale Serve -> this (127.0.0.1:8766) -> serve-web (unix socket).
// Lets a request through only when Tailscale Serve says it comes from ALLOW_LOGIN.
import http from 'node:http';
import net from 'node:net';
const ALLOW = process.env.ALLOW_LOGIN, SOCK = process.env.SOCK, PORT = +(process.env.PORT || 8766);
if (!ALLOW || !SOCK) { console.error('ALLOW_LOGIN and SOCK are required'); process.exit(1); }
const ok = (h) => h['tailscale-user-login'] === ALLOW;
const server = http.createServer((req, res) => {
  if (!ok(req.headers)) { res.writeHead(403, { 'content-type': 'text/plain' }); res.end('Forbidden\n'); return; }
  const up = http.request({ socketPath: SOCK, method: req.method, path: req.url, headers: req.headers }, (r) => {
    res.writeHead(r.statusCode, r.headers); r.pipe(res);
  });
  up.on('error', () => { if (!res.headersSent) res.writeHead(502); res.end(); });
  req.pipe(up);
});
server.on('upgrade', (req, sock, head) => {
  if (!ok(req.headers)) { sock.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n'); return; }
  const up = net.connect(SOCK, () => {
    let s = `${req.method} ${req.url} HTTP/1.1\r\n`;
    for (let i = 0; i < req.rawHeaders.length; i += 2) s += `${req.rawHeaders[i]}: ${req.rawHeaders[i + 1]}\r\n`;
    up.write(s + '\r\n'); if (head && head.length) up.write(head);
    up.pipe(sock); sock.pipe(up);
  });
  up.on('error', () => sock.destroy()); sock.on('error', () => up.destroy());
});
server.listen(PORT, '127.0.0.1');
