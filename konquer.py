#!/usr/bin/env python3
"""Read the goals from Obsidian and build the dashboard's documents into build/.

  python3 konquer.py                        read the note and build
  python3 konquer.py --config FILE          use another config
  python3 konquer.py published /_blob/...   record that build/goals.json was uploaded
"""
import argparse
import datetime
import difflib
import hashlib
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"


def load(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def clean(text):
    text = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\*\*|`|==", "", text).strip()


def parse_goals(markdown, heading, skip=()):
    """Numbered items under the heading. The first sentence is the goal, the rest and any sub-items its note."""
    goals, inside = [], False
    skip = {s.casefold() for s in skip}
    for line in markdown.splitlines():
        head = re.match(r"#+\s+(.*)", line)
        if head:
            if inside:
                break
            inside = head.group(1).strip().casefold() == heading.casefold()
            continue
        if not inside:
            continue
        item = re.match(r"(\d+)\.\s+(.+)", line)
        sub = re.match(r"\s+(?:\d+\.|[-*])\s+(.+)", line)
        if item:
            title, *rest = re.split(r"(?<=[.!?])\s+", clean(item.group(2)), maxsplit=1)
            goals.append({"number": int(item.group(1)), "title": title.rstrip("."), "parts": rest})
        elif sub and goals:
            goals[-1]["parts"].append(clean(sub.group(1)).rstrip("."))
    out = []
    for g in goals:
        if g["title"].casefold() in skip:
            continue
        note = " · ".join(g.pop("parts"))
        g["note"] = (note[:137].rstrip() + "…" if len(note) > 140 else note) or None
        out.append(g)
    if not out:
        raise SystemExit(f'Found no numbered goals under the heading "{heading}".')
    return out


def slug(text):
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40].strip("-") or "goal"


def assign_ids(goals, known):
    """Keep a goal's id when it is reworded, so the choices saved on the page stay with it.

    known: {id: {"title": latest text, "number": latest number}}. Returns (known, changes).
    """
    known = {k: dict(v) for k, v in known.items()}
    before = {k: v["title"] for k, v in known.items()}
    free, changes = set(known), []
    for g in goals:
        g["id"] = next((i for i in sorted(free) if known[i]["title"] == g["title"]), None)
        free.discard(g["id"])
    for g in goals:
        if g["id"]:
            continue
        def score(i):
            r = difflib.SequenceMatcher(None, known[i]["title"].lower(), g["title"].lower()).ratio()
            return r if r >= 0.8 or (r >= 0.5 and known[i]["number"] == g["number"]) else 0
        best = max(sorted(free), key=score, default=None)
        if best and score(best):
            g["id"] = best
            free.discard(best)
            changes.append(f"reworded: {before[best]} → {g['title']}")
        else:
            base = g["id"] = slug(g["title"])
            n = 2
            while g["id"] in known:
                g["id"], n = f"{base}-{n}", n + 1
            changes.append(f"new: {g['title']}")
        known[g["id"]] = {}
    for g in goals:
        known[g["id"]] = {"title": g["title"], "number": g["number"]}
    return known, changes


def locale(cfg):
    """The interface texts. English unless the config asks for another language."""
    code = cfg.get("language", "en")
    have = sorted(p.stem for p in (ROOT / "locales").glob("*.json"))
    if code not in have:
        raise SystemExit(f'Unknown language "{code}". Choose one of: {", ".join(have)}')
    return load(ROOT / "locales" / f"{code}.json")


def quarters(year):
    starts = [f"{year}-{m:02d}-01T00:00:00" for m in (1, 4, 7, 10)]
    return starts, starts[1:] + [f"{year + 1}-01-01T00:00:00"]


def datasets(cfg, blob_url):
    year, text = cfg["year"], locale(cfg)["sources"]
    starts, ends = quarters(year)
    out = {}
    for c in cfg["calendars"]:
        args = {"startTime": starts[0], "endTime": ends[-1], "orderBy": "startTime", "pageSize": 100}
        source = {"kind": "call", "connector": "Google Calendar", "tool": "list_events", "args": args}
        if c.get("per_quarter"):
            args.update(startTime="{{start}}", endTime="{{end}}")
            source["rules"] = {"start": {"enum": starts}, "end": {"enum": ends}}
        if c.get("id"):
            args["calendarId"] = c["id"]
        out[c["key"]] = {"title": c["name"], "description": text["calendar"].format(year=year), "source": source}
    for p in cfg["todoist"]:
        out[p["key"]] = {"title": p["name"], "description": text["todoist"],
                         "link": "https://app.todoist.com/app/project/" + p["project_id"],
                         "source": {"kind": "call", "connector": "Todoist", "tool": "get-overview", "args": {"projectId": p["project_id"]}}}
    out["choices"] = {"title": text["choices"][0], "description": text["choices"][1],
                      "source": {"kind": "store", "path": "data/users/me/konquer/goals"}}
    if blob_url:
        out["goals"] = {"title": cfg["goals"]["heading"], "description": text["goals"],
                      "source": {"kind": "file", "url": blob_url, "name": "goals.json", "format": "json"},
                      "updated": {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "by": "konquer.py"}}
    return out


HEX = re.compile(r"#[0-9a-fA-F]{6}")


def color(value):
    if not HEX.fullmatch(str(value)):
        raise SystemExit(f"Invalid colour: {value}. Write it as #rrggbb.")
    return value.lower()


def luminance(value):
    parts = [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def ink(background):
    """Dark or light text, whichever reads best on the background."""
    return max(("#1a1210", "#ffffff"), key=lambda c: contrast(c, background))


def theme_parts(cfg):
    """CSS, emblem, tagline and quarter tabs from the theme and the config."""
    folder = ROOT / "themes" / cfg.get("theme", "plain")
    theme = load(folder / "theme.json")
    if theme is None:
        have = ", ".join(sorted(p.parent.name for p in (ROOT / "themes").glob("*/theme.json")))
        raise SystemExit(f'Unknown theme "{folder.name}". Choose one of: {have}')
    text = locale(cfg)
    hero = {k: color(v) for k, v in theme["hero"].items()}
    root = "; ".join([f"--kq-hero-{k}: {v}" for k, v in hero.items()] + [
        f"--kq-tint: {color(theme['tint'])}", f"--kq-display: {re.sub(r'[;{}<>]', '', theme['display_font'])}"])
    css, tabs = [f".kq {{ {root}; }}"], []
    for i, months in enumerate(text["quarter_months"], 1):
        q = cfg["quarters"][i - 1]
        c = color(q["color"])
        css.append(f".kq-q{i} {{ --q: {c}; --q-ink: {ink(c)}; }}")
        tabs.append(f'<button type="button" class="kq-tab kq-q{i}" data-q="{i}" aria-pressed="false"><b>Q{i}</b>'
                    f'<span class="kq-range kq-small">{html.escape(months)}</span><span class="kq-range kq-small">{html.escape(q.get("mood", ""))}</span>'
                    f'<span class="kq-small"><span data-draw="goals-q{i}" data-source="goal_count" data-field="q{i}" data-row="0">—</span> <span data-draw="goals-unit-q{i}">—</span></span></button>')
    tagline = theme.get("tagline", {})
    emblem = folder / "emblem.svg"
    return {"THEME": "\n".join(css), "TABS": "\n      ".join(tabs), "TAGLINE": html.escape(tagline.get(cfg.get("language", "en"), tagline.get("en", ""))),
            "EMBLEM": emblem.read_text(encoding="utf-8").strip() if emblem.exists() else ""}


def find_note(path, heading):
    """The note or, if it was renamed, the only one in the same folder that has the heading."""
    if path.exists():
        return path
    pattern = re.compile(rf"^#+\s+{re.escape(heading)}\s*$", re.M | re.I)
    hits = [p for p in sorted(path.parent.glob("*.md")) if pattern.search(p.read_text(encoding="utf-8"))]
    if len(hits) != 1:
        raise SystemExit(f"Cannot find the note: {path}")
    print(f"• {path.name} is gone, reading {hits[0].name}. Update goals.note in config.json.")
    return hits[0]


def page(cfg):
    js = lambda v: json.dumps(v, ensure_ascii=False).replace("<", "\\u003c")
    text = locale(cfg)
    names = [c["name"] for c in cfg["calendars"]] + ["Todoist"]
    main_project = cfg["todoist"][0]
    values = {
        **theme_parts(cfg),
        **{f"t:{k}": html.escape(v) for k, v in text.items() if isinstance(v, str)},
        "LANG": cfg.get("language", "en"), "TITLE": html.escape(cfg["title"]), "YEAR": str(int(cfg["year"])),
        "SECTIONS": main_project["key"], "TASKS_HEADING": html.escape(text["tasks_heading"].format(project=main_project["name"])),
        "LEGEND": "".join(f'<span><i class="kq-dot kq-c{i}"></i>{html.escape(n)}</span>' for i, n in enumerate(names)),
        "COLORS": " ".join(f".kq-c{i} {{ background-color: var(--kq{i}); }}" for i in range(len(names))),
        "CALENDARS": js([c["key"] for c in cfg["calendars"]]), "PROJECTS": js([p["key"] for p in cfg["todoist"]]),
        "STRIP": js(cfg.get("strip_from_titles", [])), "LOCALE": js(text["locale"]), "STRINGS": js(text["js"]), "CALC": js(text["calc"]),
    }
    return re.sub(r"@@([A-Z_]+|t:[a-z_]+)@@", lambda m: values[m.group(1)], (ROOT / "index.html").read_text(encoding="utf-8"))


def digest(rows):
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="config.json")
    ap.add_argument("command", nargs="?", choices=["build", "published"], default="build")
    ap.add_argument("url", nargs="?")
    a = ap.parse_args()
    path = (ROOT / a.config).resolve()
    cfg = load(path)
    if cfg is None:
        raise SystemExit("config.json is missing. Copy config.example.json and fill in your own values.")
    local = ROOT / "local" / path.stem
    state = load(local / "published.json", {})
    if a.command == "published":
        if not re.fullmatch(r"/_blob/[0-9a-f]+", a.url or ""):
            raise SystemExit("Give the address the upload returned, /_blob/...")
        state = {"url": a.url, "digest": digest(load(BUILD / "goals.json")["rows"])}
        dump(local / "published.json", state)

    g = cfg["goals"]
    note = Path(g["note"]).expanduser()
    note = note if note.is_absolute() else ROOT / note
    note = find_note(note, g["heading"])
    rows = parse_goals(note.read_text(encoding="utf-8"), g["heading"], g.get("skip", []))
    known, changes = assign_ids(rows, load(local / "ids.json", {}))
    dump(local / "ids.json", known)
    for r in rows:
        r["note"] = g.get("notes", {}).get(r["id"], r["note"])

    dump(BUILD / "goals.json", {"rows": rows, "meta": [{"label": locale(cfg)["sources"]["note"], "value": note.name}]})
    starts, ends = quarters(cfg["year"])
    dump(BUILD / "dash" / "meta.json", {"title": cfg["title"], "lang": cfg.get("language", "en")})
    dump(BUILD / "dash" / "params.json", {"start": starts[0], "end": ends[0]})
    for old in (BUILD / "datasets").glob("*.json"):
        old.unlink()
    for key, doc in datasets(cfg, state.get("url")).items():
        dump(BUILD / "datasets" / f"{key}.json", doc)
    text = page(cfg)
    dump(BUILD / "files" / "index.html.json", {"text": text})
    (BUILD / "page.js").write_text(text[text.index("<script>") + 8:text.rindex("</script>")], encoding="utf-8")

    for c in changes:
        print("•", c)
    print(f"{len(rows)} goals read.", "They are already published." if state.get("digest") == digest(rows) else "They have changed: upload build/goals.json.")


if __name__ == "__main__":
    sys.exit(main())
