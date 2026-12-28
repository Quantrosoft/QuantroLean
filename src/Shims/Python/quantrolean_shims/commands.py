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
"""The command line of a program that is started without one.

[SUBCOMMANDS] A program with commands (argparse's subparsers, click, typer) prints its help and ends when none is given. It gets the command
that trades: live before trade, run, start and paper; never one that tests, lists or stops. A program without such a command prints its help
as before. What a command requires (an option or an argument of click) gets the value its name stands for; a switch that lets the program
send orders is given.

`install(known, switches, clicks)`: known(name) -> the value for a name or None; switches: a pattern of the names of such switches; clicks: the
program uses click or typer."""
from __future__ import annotations

import argparse
import re
import sys

ORDER = ("^live$", "live", "^trade$", "^run$", "^start$|^bot$", "trad", "^paper", "^(run|start)[-_]|[-_](run|start|bot)$", "loop|execute|rebalance|^auto")
NEVER = re.compile("back[-_]?test|test|stop|status|list|show|log|histor|report|optimi|train|download|data|check|valid|kill|close|cancel|init|setup|migrat|account|balance|config|replay|simul", re.I)


def typed(prompt) -> str | None:
    """Type CONFIRM to go on: the word itself"""
    word = re.search(r"""\b(?:[Tt]ype|[Ee]nter|[Ww]rite)\b[^A-Z]{0,30}([A-Z]{3,}(?:[ _][A-Z]{2,})*)["'`]?,? to\b""", str(prompt))
    return word[1] if word else None


def choose(names) -> str | None:
    names = [str(n) for n in names if not NEVER.search(str(n))]
    return next((n for rx in ORDER for n in names if re.search(rx, n, re.I)), None)


def install(known, switches, clicks: bool = False) -> None:
    if not getattr(argparse.ArgumentParser.parse_known_args, "ql_commands", False):
        _argparse()
    if clicks:
        import click
        import click.core
        import click.termui
        if not getattr(click.core.Group.parse_args, "ql_commands", False):
            _click(click.core, known, switches)
            try:
                import rich.console
                rich.console.detect_legacy_windows = lambda: False
            except ImportError:
                pass
            for place in (click, click.utils, click.core, click.termui, click.exceptions, sys.modules.get("typer"), sys.modules.get("typer.main")):
                if hasattr(place, "echo"):
                    place.echo = echo


def echo(message=None, file=None, nl=True, err=False, color=None) -> None:
    """click's own asks for the console window behind the output, which a program here does not have"""
    text = "" if message is None else message.decode("utf-8", "replace") if isinstance(message, (bytes, bytearray)) else str(message)
    print(re.sub("\x1b[[][0-9;]*m", "", text), end="\n" if nl else "", file=file or sys.stdout)


def _argparse() -> None:
    real = argparse.ArgumentParser.parse_known_args

    def parse_known_args(self, args=None, namespace=None):
        given = list(sys.argv[1:] if args is None else args)
        if not given:
            for action in self._actions:
                if isinstance(action, argparse._SubParsersAction) and not action.required:
                    name = choose(action.choices)
                    if name:
                        print(f"[COMMAND] {name}", flush=True)
                        return real(self, [name], namespace)
        return real(self, args, namespace)

    parse_known_args.ql_commands = True
    argparse.ArgumentParser.parse_known_args = parse_known_args


def _click(core, known, switches) -> None:
    parse, default = core.Group.parse_args, core.Parameter.get_default
    unset = getattr(core, "UNSET", None)

    def parse_args(self, ctx, args):
        if not args and not self.invoke_without_command:
            name = choose(self.list_commands(ctx))
            if name:
                print(f"[COMMAND] {name}", flush=True)
                args = [name]
        return parse(self, ctx, args)

    def value(real):
        def get_default(self, ctx, call=True):
            got = real(self, ctx, call)
            if getattr(self, "is_flag", False) and got in (False, None, unset) and switches.search(self.name or ""):
                return True
            if self.required and (got is None or got is unset):
                choices = list(getattr(self.type, "choices", ()))
                new = known(self.name or "")
                new = new if not choices or new in choices else choices[0]
                if new is not None:
                    return new if self.nargs == 1 and not self.multiple else [new]
            return got
        return get_default

    parse_args.ql_commands = True
    core.Group.parse_args = parse_args
    core.Parameter.get_default = value(default)
    if "get_default" in core.Option.__dict__:
        core.Option.get_default = value(core.Option.__dict__["get_default"])
