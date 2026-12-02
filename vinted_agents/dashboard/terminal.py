"""The Info Desk: a real terminal in the dashboard that starts Claude Code in this project.

Security: a web terminal can run any command on your laptop, so
  * the dashboard only listens on 127.0.0.1 (this laptop only)
  * the websocket needs a random token that changes every time the dashboard starts
  * the websocket rejects connections whose Origin isn't the dashboard itself
    (otherwise any website you visit could connect to it)
"""
from __future__ import annotations

import codecs
import fcntl
import json
import os
import pty
import secrets
import select
import shlex
import shutil
import signal
import struct
import termios
from pathlib import Path

from flask import request
from flask_sock import Sock

from ..config import ROOT

TOKEN = secrets.token_urlsafe(32)
# absolute path, because the desktop launcher starts us without your shell's PATH
CLAUDE = shutil.which("claude") or str(Path.home() / ".local/bin/claude")


def _set_size(fd: int, cols: int, rows: int) -> None:
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))


def register(app, port: int) -> None:
    sock = Sock(app)
    allowed = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    @sock.route("/term")
    def term(ws):
        if request.args.get("token") != TOKEN or request.headers.get("Origin") not in allowed:
            ws.close()
            return
        pid, fd = pty.fork()
        if pid == 0:  # child: login shell that starts Claude Code, then drops to a normal shell
            os.chdir(ROOT)
            env = dict(os.environ, TERM="xterm-256color", COLORTERM="truecolor")
            shell = env.get("SHELL", "/bin/zsh")
            os.execvpe(shell, [shell, "-l", "-c", f"{shlex.quote(CLAUDE)}; exec {shell} -l"], env)
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        try:
            while True:
                ready, _, _ = select.select([fd], [], [], 0.02)
                if fd in ready:
                    try:
                        data = os.read(fd, 65536)
                    except OSError:
                        break
                    if not data:
                        break
                    ws.send(decoder.decode(data))
                msg = ws.receive(timeout=0)
                if msg is None:
                    continue
                if msg.startswith("\x00resize:"):
                    cols, rows = json.loads(msg[len("\x00resize:"):])
                    _set_size(fd, int(cols), int(rows))
                else:
                    os.write(fd, msg.encode())
        except Exception:
            pass  # browser tab closed
        finally:
            try:
                os.kill(pid, signal.SIGHUP)
                os.waitpid(pid, 0)
            except Exception:
                pass
            os.close(fd)
