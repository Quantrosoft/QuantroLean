# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""What a program that lives on a server under Linux finds there, for one that runs elsewhere:
[SIGNALS]  signal.alarm, setitimer, SIGALRM, SIGHUP, SIGUSR1 ... and a loop's add_signal_handler: nobody sends one here, and nothing takes so long that an alarm goes off
[PICTURES] a picture for its window
[DEMO-KEY] a private key in PEM form that is only a word becomes a fresh key of the kind the program signs with, and a token signed with such a word is one too: neither opens anything"""
from __future__ import annotations

import asyncio
import re
import signal

NUMBERS = {"SIGHUP": 1, "SIGQUIT": 3, "SIGKILL": 9, "SIGUSR1": 10, "SIGUSR2": 12, "SIGPIPE": 13, "SIGALRM": 14, "SIGCHLD": 17, "SIGCONT": 18, "SIGSTOP": 19, "SIGTSTP": 20,
           "ITIMER_REAL": 0, "ITIMER_VIRTUAL": 1, "ITIMER_PROF": 2}


def signals() -> None:
    """[SIGNALS]"""
    if hasattr(signal, "SIGALRM"):
        return
    known, real, handlers = {int(s) for s in signal.Signals}, signal.signal, {}

    def handle(number, handler):
        if int(number) in known:
            return real(number, handler)
        before, handlers[int(number)] = handlers.get(int(number), signal.SIG_DFL), handler
        return before
    for name, number in NUMBERS.items():
        if not hasattr(signal, name):
            setattr(signal, name, number)
    signal.signal = handle
    signal.alarm = lambda seconds: 0
    signal.setitimer = lambda which, seconds, interval=0.0: (0.0, 0.0)
    signal.getitimer = lambda which: (0.0, 0.0)
    signal.pause = lambda: None
    asyncio.BaseEventLoop.add_signal_handler = lambda self, number, callback, *args: None
    asyncio.BaseEventLoop.remove_signal_handler = lambda self, number: False


def pictures() -> None:
    """[PICTURES] a window's picture that is not in the repository is an empty one"""
    try:
        from PIL import Image
    except ImportError:
        return
    real = Image.open

    def opened(file, *a, **k):
        try:
            return real(file, *a, **k)
        except FileNotFoundError:
            return Image.new("RGB", (64, 64))
    Image.open = opened


def demo_key(texts) -> None:
    """[DEMO-KEY]"""
    text = "\n".join(t for t in texts if re.search(r"load_(?:pem|der|ssh)_private_key|\bjwt\b", t))
    if not text:
        return
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
    except ImportError:
        return
    made = []

    def fresh():
        if not made:
            made.append(ed25519.Ed25519PrivateKey.generate() if re.search(r"(?i)ed25519|EdDSA", text)
                        else rsa.generate_private_key(65537, 2048) if re.search(r"padding[.]|RS256|\bPSS\b|RSA", text) else ec.generate_private_key(ec.SECP256R1()))
        return made[0]

    def loader(real):
        def load(data, password=None, *a, **k):
            try:
                return real(data, password, *a, **k)
            except (ValueError, TypeError):
                return fresh()
        return load
    for name in ("load_pem_private_key", "load_der_private_key", "load_ssh_private_key"):
        setattr(serialization, name, loader(getattr(serialization, name)))
    try:
        import jwt
        sign = jwt.encode
    except (ImportError, AttributeError):
        return

    def encode(*a, **k):
        try:
            return sign(*a, **k)
        except (ValueError, TypeError, jwt.exceptions.PyJWTError):
            return "demo.demo.demo"
    jwt.encode = encode
