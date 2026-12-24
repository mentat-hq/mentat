"""relay.py tcp PORT SOCK  (inside: port to socket)   |   relay.py unix SOCK PORT  (outside: socket to port)"""
import socket, sys, threading
kind, a, b = sys.argv[1:4]
if kind == "tcp":
    srv = socket.create_server(("127.0.0.1", int(a)))
else:
    srv = socket.socket(socket.AF_UNIX); srv.bind(a); srv.listen(16)
def pump(x, y):
    try:
        while d := x.recv(65536): y.sendall(d)
    except OSError: pass
    for s in (x, y):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass
while True:
    c, _ = srv.accept()
    try:
        if kind == "tcp": o = socket.socket(socket.AF_UNIX); o.connect(b)
        else: o = socket.create_connection(("127.0.0.1", int(b)))
    except OSError: c.close(); continue
    threading.Thread(target=pump, args=(c, o), daemon=True).start(); threading.Thread(target=pump, args=(o, c), daemon=True).start()
