"""Local per-material settings and optional location hints. No server connection."""
import json
import os
from pathlib import Path

from engine import Sample, parse_route
from windows_input import BINDINGS

# These are example cluster positions. They are not used for navigation or
# identifying an item. Different server builds can have different node tables.
SPOTS = {
    "Miner": {
        "Copper Ore": (5, "Central Thanalan", 19.1, 25.6),
        "Tin Ore": (10, "Central Thanalan", 20, 22),
        "Zinc Ore": (10, "Central Thanalan", 20, 22),
        "Obsidian": (10, "Western Thanalan", 22.3, 28.6),
        "Rock Salt": (15, "Central Thanalan", 14.5, 22.6),
        "Iron Sand": (15, "Western Thanalan", 24.3, 18.7),
        "Iron Ore": (15, "Western Thanalan", 27, 17),
        "Alumen": (20, "Eastern Thanalan", 17, 20),
        "Silver Ore": (25, "South Shroud", 15, 19),
        "Bomb Ash": (30, "Southern Thanalan", 22, 29),
        "Mythril Ore": (35, "Southern Thanalan", 25, 41),
        "Electrum Ore": (45, "Upper La Noscea", 30, 25),
        "Cobalt Ore": (50, "Northern Thanalan", 22, 24),
        "Doman Iron Ore": (65, "Yanxia", 33, 22),
        "Bismuth Ore": (85, "Mare Lamentorum", 29, 35),
        "Manganese Ore": (90, "Elpis", 27, 11)
    },
    "Botanist": {
        "Maple Log": (5, "Central Shroud", 23.1, 18.8),
        "Maple Sap": (5, "North Shroud", 25, 27),
        "Ash Log": (10, "Central Shroud", 26.3, 20.4),
        "Elm Log": (15, "Central Shroud", 21.2, 20.4),
        "Cotton Boll": (15, "Central Shroud", 22, 24),
        "Lavender": (15, "Central Shroud", 22, 24),
        "Moko Grass": (15, "Western Thanalan", 24.5, 18.8),
        "Sunset Wheat": (15, "Middle La Noscea", 22, 19),
        "Yew Log": (20, "East Shroud", 15, 27),
        "Walnut Log": (25, "South Shroud", 23, 21),
        "Flax": (35, "South Shroud", 17, 28),
        "Oak Log": (35, "South Shroud", 16, 30),
        "Mahogany Log": (40, "Eastern La Noscea", 19, 25),
        "Rosewood Log": (50, "East Shroud", 16, 23),
        "Cedar Log": (50, "Coerthas Western Highlands", 28, 30),
        "Beech Log": (65, "The Fringes", 10, 16)
    },
}

MODES = {"One node": "single", "I move between nodes": "manual", "Follow a route": "route"}


def valid_name(s):
    return isinstance(s, str) and 0 < len(s) <= 42 and s.isprintable() and bool(s.strip())


class Profiles:
    def __init__(self, path=None):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
        self.path = path or (base / "Fieldhand" / "settings.json")
        self.job = "Miner"
        self.selected = {job: next(iter(spots)) for job, spots in SPOTS.items()}
        self.items = {job: {} for job in SPOTS}
        self.target, self.confirm, self.delay = "F12", "Num 0", 2.8
        self.warning = ""
        self.writable = True
        if self.path.exists():
            try:
                self._load()
            except (ValueError, KeyError, TypeError, OSError, AttributeError, OverflowError):
                self.warning = "Could not load settings. Saving disabled. See README for recovery."
                self.writable = False

    def _load(self):
        if self.path.stat().st_size > 4_000_000:
            raise ValueError()
        d = json.loads(self.path.read_text(encoding="utf-8"))
        if d['format'] != 1 or d['job'] not in SPOTS:
            raise ValueError()
        items = {job: {} for job in SPOTS}
        for job in SPOTS:
            if not valid_name(d["selected"][job]):
                raise ValueError()
            for name, obj in d["items"][job].items():
                if not valid_name(name) or not isinstance(obj.get("route", ""), str):
                    raise ValueError()
                route = obj.get("route", "")
                parse_route(route)
                sample = Sample.load(obj["sample"]) if "sample" in obj else None
                items[job][name] = dict(route=route, sample=sample)
        t, c, delay = d["target"], d["confirm"], float(d["delay"])
        if t not in BINDINGS or c not in BINDINGS or t == c or not 1.8 <= delay <= 10:
            raise ValueError()
        self.job, self.selected, self.items = d["job"], d["selected"], items
        self.target, self.confirm, self.delay = t, c, delay

    @property
    def name(self):
        return self.selected[self.job]

    @property
    def current(self):
        return self.items[self.job].setdefault(self.name, dict(route="", sample=None))

    def names(self):
        return list(dict.fromkeys([*SPOTS[self.job], *self.items[self.job], self.name]))

    def hint(self):
        spot = SPOTS[self.job].get(self.name)
        if not spot:
            return "Custom material   /   use your gathering log"
        level, area, x, y = spot
        return f"Lv. {level}  ·  {area}   /   X {x:g}    Y {y:g}"

    def save(self):
        if not self.writable:
            return False
        items = {}
        for job, objects in self.items.items():
            items[job] = {}
            for name, obj in objects.items():
                out = {"route": obj["route"]}
                if obj["sample"] is not None:
                    out["sample"] = obj["sample"].save()
                items[job][name] = out
        data = dict(format=1, job=self.job, selected=self.selected, items=items,
                    target=self.target, confirm=self.confirm, delay=self.delay)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temp, self.path)
        return True
