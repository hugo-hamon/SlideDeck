"""Top bar icon that runs the SlideDeck server in the background, without a terminal.

The menu opens the home page, shows the server log and stops the server. It needs the
system's GTK bindings (python3-gi and gir1.2-ayatanaappindicator3-0.1 on Ubuntu), so it runs
with /usr/bin/python3, while the server itself runs with the .venv (see tools/slidedeck).
"""

import argparse
import os
import signal
import subprocess
import sys
import webbrowser
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("AyatanaAppIndicator3", "0.1")
from gi.repository import AyatanaAppIndicator3 as AppIndicator  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ICON = ROOT / "deck" / "favicon.svg"
LOG = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "slidedeck"
LABELS = {
    "en": {"open": "Open SlideDeck", "log": "Server log", "quit": "Stop the server"},
    "fr": {"open": "Ouvrir SlideDeck", "log": "Journal du serveur", "quit": "Arrêter le serveur"},
}


def language() -> str:
    """Menu language from the system locale: French or English."""
    for name in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        if value := os.environ.get(name):
            return "fr" if value.startswith("fr") else "en"
    return "en"


class Tray:
    """Owns the server process: the icon lives as long as the server does."""

    def __init__(self, python: str, args: list[str], port: int) -> None:
        self.url = f"http://localhost:{port}/"
        LOG.mkdir(parents=True, exist_ok=True)
        self.log = LOG / "server.log"
        with self.log.open("w") as output:
            self.server = subprocess.Popen(
                [python, "-u", str(ROOT / "tools" / "serve.py"), "--open", *args],
                stdout=output,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
            )
        labels = LABELS[language()]
        self.indicator = AppIndicator.Indicator.new(
            "slidedeck", str(ICON), AppIndicator.IndicatorCategory.APPLICATION_STATUS
        )
        self.indicator.set_title("SlideDeck")
        self.indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
        menu = Gtk.Menu()
        for key, action in (("open", self.open), ("log", self.show_log), ("quit", self.quit)):
            if key == "quit":
                menu.append(Gtk.SeparatorMenuItem())
            item = Gtk.MenuItem(label=labels[key])
            item.connect("activate", action)
            menu.append(item)
        menu.show_all()
        self.indicator.set_menu(menu)
        GLib.timeout_add_seconds(1, self.watch)
        for number in (signal.SIGINT, signal.SIGTERM):
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, number, self.quit)

    def open(self, *_: object) -> None:
        webbrowser.open(self.url)

    def show_log(self, *_: object) -> None:
        subprocess.Popen(["xdg-open", str(self.log)])

    def watch(self) -> bool:
        """The server stopped by itself (already running elsewhere, crash): remove the icon."""
        if self.server.poll() is None:
            return True
        Gtk.main_quit()
        return False

    def quit(self, *_: object) -> bool:
        if self.server.poll() is None:
            self.server.terminate()
            try:
                self.server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.server.kill()
        Gtk.main_quit()
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Runs the server behind a top bar icon.")
    parser.add_argument("--python", default=sys.executable, help="interpreter of the server")
    parser.add_argument("--port", type=int, default=8000)
    known, rest = parser.parse_known_args()
    Tray(known.python, [*rest, "--port", str(known.port)], known.port)
    Gtk.main()


if __name__ == "__main__":
    main()
