"""Refresh the additive collab index from Battle Cats Wiki release-order rows."""
import json
import re
import sys
import urllib.request
from urllib.error import HTTPError
from html.parser import HTMLParser
from pathlib import Path

SOURCE = "https://battlecats.miraheze.org/wiki/Cat_Release_Order"
API = ("https://battlecats.miraheze.org/w/api.php?action=parse"
       "&page=Cat_Release_Order&prop=text&format=json&formatversion=2")
TARGET = Path(__file__).with_name("collabs.json")
ALIASES = {
    "Baki Hanma": "Baki",
    "Demon Slayer: Kimetsu no Yaiba": "Demon Slayer",
    "Fate/Stay Night: Heaven's Feel": "Fate/stay night [HF]",
    "LINE Pokopang!": "LINE Pokopang",
    "Mentori": "MENTORI",
    "Neon Genesis Evangelion": "EVANGELION",
    "Pikotaro": "PIKOTARO",
    "Power Pro Baseball": "PowerPro Baseball",
    "Puella Magi Madoka Magica": "Madoka Magica",
}


class ReleaseTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = []
        self.names = set()
        self.rows = {}
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.cells = []
        elif tag == "td":
            self.in_cell = True
            self.cells.append("")
            self.names = set()
        elif tag == "a" and self.in_cell:
            title = dict(attrs).get("title") or ""
            name, sep, _ = title.partition(" Collaboration Event")
            if title.startswith("River City Clash Capsules"):
                self.names.add("River City")
            elif sep and name and name.isprintable() and len(name) <= 128:
                self.names.add(ALIASES.get(name, name))

    def handle_data(self, data):
        if self.in_cell and self.cells:
            self.cells[-1] += data

    def handle_endtag(self, tag):
        if tag == "td":
            self.in_cell = False
        if tag != "tr" or len(self.cells) < 5:
            return
        value = self.cells[0].strip()
        if not re.fullmatch(r"[0-9]{1,5}", value) or len(self.names) != 1:
            return
        number = int(value)
        name = next(iter(self.names))
        if self.rows.setdefault(number, name) != name:
            raise ValueError(f"Conflicting Wiki rows for {number}")


def merge(groups, rows):
    # Existing assignments include intentional splits such as Kerihime.
    seen = {i for ids in groups.values() for i in ids}
    if len(seen) != sum(map(len, groups.values())):
        raise ValueError("Duplicate collab ID")
    if len(seen.intersection(rows)) < len(seen) * 0.70:
        raise ValueError("Wiki coverage dropped; keeping existing index")
    for number, name in sorted(rows.items()):
        if number not in seen:
            groups.setdefault(name, []).append(number)
    return {name: sorted(ids) for name, ids in groups.items()}


class WikiDenied(Exception):
    """Both public sources explicitly denied access."""


def fetch_page():
    denied = 0
    headers = {"User-Agent": "BCData-Auto/1.0 (+https://github.com/SploeCyber/BCData-Auto)"}
    for url in (API, SOURCE):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=45) as response:
                text = response.read().decode("utf-8")
            if url == API:
                text = json.loads(text)["parse"]["text"]
            if not isinstance(text, str) or "<tr" not in text:
                raise ValueError("Missing release table")
            print("Fetched release table via", "MediaWiki API" if url == API else "Wiki page")
            return text
        except (OSError, ValueError, KeyError, TypeError) as exc:
            if isinstance(exc, HTTPError) and exc.code == 403:
                denied += 1
            print(f"Failed to read {url}: {exc}", file=sys.stderr)
    if denied == 2:
        raise WikiDenied
    raise SystemExit("Cannot refresh collabs from Wiki. Existing index preserved.")


def main():
    previous = json.loads(TARGET.read_text(encoding="utf-8"))
    if not isinstance(previous, dict) or not previous or not all(
        name.strip() and isinstance(ids, list) and ids
        and all(type(i) is int and 0 <= i < 100000 for i in ids)
        for name, ids in previous.items()
    ):
        raise ValueError("Invalid collab index")
    ids = [i for group in previous.values() for i in group]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate collab ID")
    if sys.argv[1:] == ["--ci"]:
        try:
            html = fetch_page()
        except WikiDenied:
            print("::warning::Wiki returned HTTP 403. Refresh skipped. Existing index validated.")
            print(f"Existing index: {len(previous)} groups, {len(ids)} cats")
            sys.exit(3)
    elif len(sys.argv) == 2:
        html = Path(sys.argv[1]).read_text(encoding="utf-8")
    else:
        html = fetch_page()
    parser = ReleaseTable()
    parser.feed(html)
    parser.close()
    groups = merge(previous, parser.rows)
    lines = [f"  {json.dumps(k, ensure_ascii=False)}: {v}" for k, v in groups.items()]
    tmp = TARGET.with_suffix(".tmp")
    tmp.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")
    tmp.replace(TARGET)
    print(len(groups), "groups,", sum(map(len, groups.values())), "cats")


if __name__ == "__main__":
    main()
