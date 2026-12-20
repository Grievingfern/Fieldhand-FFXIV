"""Gathering state machine shared by the live adapter and the dry run.

The adapter owns all game interaction. Only this module decides when to act.
"""
from __future__ import annotations

import base64
import math
import re
import statistics
import time
from dataclasses import dataclass

WIDTH, HEIGHT = 112, 20
MIN_MATCH = 0.87
MAX_LEGS, MAX_NODES = 24, 60
DIRECTIONS = "WASDQE"


class Halt(Exception):
    """An expected stop. Show the reason and do not retry automatically."""


def correlation(a: bytes, b: bytes) -> float:
    """Normalized brightness correlation. Flat images never count as matches."""
    if len(a) != len(b) or not a:
        return 0.0
    n = len(a)
    sa, sb = sum(a), sum(b)
    va = n * sum(x*x for x in a) - sa*sa
    vb = n * sum(x*x for x in b) - sb*sb
    if min(va, vb) < (n * 10) ** 2:
        return 0.0
    dot = n * sum(x*y for x, y in zip(a, b)) - sa*sb
    return dot / math.sqrt(va * vb)


@dataclass(frozen=True)
class Patch:
    x: int
    y: int
    pixels: bytes

    def validate(self, size):
        w, h = size
        if (type(self.x) is not int or type(self.y) is not int or
            not WIDTH//2 <= self.x <= w-WIDTH//2 or
            not HEIGHT//2 <= self.y <= h-HEIGHT//2 or
            len(self.pixels) != WIDTH*HEIGHT):
            raise ValueError("Point at text away from the edge of the game window.")
        if statistics.pstdev(self.pixels) < 15:
            raise ValueError("Too little contrast. Aim at bright lettering in windowed mode.")

    def save(self):
        return [self.x, self.y, base64.b64encode(self.pixels).decode('ascii')]

    @classmethod
    def load(cls, raw):
        x, y, data = raw
        return cls(x, y, base64.b64decode(data, validate=True))


@dataclass(frozen=True)
class Sample:
    size: tuple[int, int]
    header: Patch
    row: Patch

    def validate(self):
        w, h = self.size
        if any(type(n) is not int or not 320 <= n <= 32768 for n in (w, h)):
            raise ValueError("Invalid window size. Capture both labels again.")
        self.header.validate(self.size)
        self.row.validate(self.size)
        if self.row.y - self.header.y < HEIGHT or abs(self.row.x - self.header.x) > min(w//2, 1100):
            raise ValueError("Choose the panel heading first, then an item name below it.")
        if correlation(self.header.pixels, self.row.pixels) >= MIN_MATCH:
            raise ValueError("Choose two different labels.")

    def save(self):
        return dict(size=list(self.size), header=self.header.save(), row=self.row.save())

    @classmethod
    def load(cls, data):
        sample = cls(tuple(data["size"]), Patch.load(data["header"]), Patch.load(data["row"]))
        sample.validate()
        return sample


@dataclass(frozen=True)
class View:
    header: float
    row: float

    @property
    def matches(self):
        return self.header >= MIN_MATCH and self.row >= MIN_MATCH

    @property
    def gone(self):
        # A partial match (e.g. a changed row) must never trigger movement.
        return self.header < 0.52 and self.row < 0.52

    def describe(self):
        return f"Panel {max(0,self.header):.0%}  /  item {max(0,self.row):.0%}"


@dataclass(frozen=True)
class Move:
    keys: str
    seconds: float


def parse_route(text):
    """Each nonempty line is one leg. A comma separates movements within it."""
    route = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        leg = []
        for token in line.upper().strip().split(","):
            match = re.fullmatch(r"\s*([WASDQE]{1,2}|-)\s+(\d{1,2}(?:\.\d{1,3})?)\s*", token)
            if not match:
                raise ValueError(f"On line {line_no}, try W 1.50, E 0.75 or - 0.50 for a pause.")
            keys, duration = match.groups()
            keys = "" if keys == "-" else keys
            if len(keys) == 2 and (len(set(keys)) != 2 or not set(keys).intersection("WS")
                                   or set(keys) == set("WS")):
                raise ValueError(f"On line {line_no}, use one key or a forward/back diagonal.")
            if not 0.05 <= float(duration) <= 20:
                raise ValueError(f"Each step on line {line_no} must last 0.05 to 20 seconds.")
            leg.append(Move(keys, float(duration)))
        if len(leg) > 40 or sum(step.seconds for step in leg) > 45 or not any(s.keys for s in leg):
            raise ValueError(f"Line {line_no} needs movement within 40 steps and 45 seconds.")
        route.append(tuple(leg))
    if len(route) > MAX_LEGS:
        raise ValueError(f"Keep a route to {MAX_LEGS} legs or fewer.")
    return tuple(route)


class Teach:
    """Measure movement only during an explicit teaching session. Ignore idle gaps at stops."""
    def __init__(self, now):
        self.started = self.changed = now
        self.held = ""
        self.parts = []
        self.lines = []

    def observe(self, keys, now):
        if now - self.started > 300:
            raise Halt("Teaching timed out after 5 minutes. Previous route kept.")
        if keys == self.held:
            return
        elapsed = round(now - self.changed, 2)
        if self.held and elapsed > 20:
            raise Halt("A movement exceeded 20 seconds. Teach shorter legs.")
        # Brief overlaps happen when changing direction. Skip them.
        if self.held and elapsed >= 0.05:
            self.parts.append(f"{self.held} {elapsed:.2f}")
        self.held, self.changed = keys, now

    def mark(self, now):
        self.observe("", now)
        if not self.parts:
            return False
        line = ", ".join(self.parts)
        parse_route(line)
        if len(self.lines) >= MAX_LEGS:
            raise Halt(f"Limit reached ({MAX_LEGS} legs). Finish a shorter route.")
        self.lines.append(line)
        self.parts = []
        return True

    def finish(self, now):
        self.mark(now)
        if not self.lines:
            raise Halt("No movement measured. Previous route kept.")
        return "\n".join(self.lines)


@dataclass(frozen=True)
class Plan:
    mode: str = "single"
    nodes: int = 1
    route: tuple = ()
    quick: bool = False
    open_first: bool = False
    delay: float = 2.8
    target: str = "F12"
    confirm: str = "Num 0"

    def validate(self):
        if self.mode not in ("single", "manual", "route"):
            raise ValueError("Choose a run mode.")
        if type(self.nodes) is not int or not 1 <= self.nodes <= MAX_NODES:
            raise ValueError(f"Use a node limit from 1 to {MAX_NODES}.")
        if self.mode == "single" and self.nodes != 1:
            raise ValueError("Single node requires a limit of one.")
        if self.mode == "route" and (not self.route or self.nodes < 2):
            raise ValueError("Teach or enter a route and choose at least 2 nodes.")
        if not 1.8 <= self.delay <= 10.0:
            raise ValueError("Use 1.8 to 10 seconds between clicks.")
        if self.target == self.confirm:
            raise ValueError("Choose different target and confirm keys.")


class Runner:
    """Cooperative waits keep the stop key and foreground checks responsive."""
    def __init__(self, io, plan, report, stop, clock=time):
        self.io, self.plan = io, plan
        self.report, self.stop, self.clock = report, stop, clock
        self.nodes = self.clicks = 0
        self.deadline = 0

    def say(self, text):
        self.report(text, self.nodes, self.clicks)

    def check(self):
        if self.stop.is_set():
            raise Halt("Stopped by user.")
        if self.clock.monotonic() >= self.deadline:
            raise Halt("Session reached its 30-minute limit.")
        self.io.guard()

    def wait(self, delay):
        end = self.clock.monotonic() + delay
        while True:
            self.check()
            remaining = end - self.clock.monotonic()
            if remaining <= 0:
                return
            self.clock.sleep(min(0.025, remaining))

    def read(self):
        self.check()
        return self.io.observe()

    def tap(self, key):
        self.check()
        self.io.press(key)
        try:
            self.wait(0.095)
        finally:
            self.io.release()

    def find_panel(self, timeout):
        end = self.clock.monotonic() + timeout
        matches = 0
        mismatch_at = None
        while self.clock.monotonic() < end:
            view = self.read()
            if view.matches:
                matches += 1
                if matches >= 2:
                    return
            else:
                matches = 0
            if view.header >= MIN_MATCH and view.row < MIN_MATCH:
                if mismatch_at is None:
                    mismatch_at = self.clock.monotonic()
                if self.clock.monotonic() - mismatch_at > 1.1:
                    raise Halt(f"Different material or row. {view.describe()}. No click.")
            else:
                mismatch_at = None
            self.wait(0.15)
        raise Halt(f"Could not verify the gathering window. {view.describe()}.")

    def enter_node(self):
        first = self.nodes == 0
        if not first and self.plan.mode == "manual":
            self.say("Move to the next node and open its gathering window.")
            return self.find_panel(120)
        # Require two blank frames before using the optional target keys.
        if (not first or self.plan.open_first) and self.read().gone:
            self.wait(0.3)
            if self.read().gone:
                self.say(f"Targeting nearby object with {self.plan.target} and {self.plan.confirm}.")
                self.tap(self.plan.target)
                self.wait(0.40)
                if self.read().gone:
                    self.tap(self.plan.confirm)
        self.find_panel(7 if not first or self.plan.open_first else 3)

    def gather(self):
        # A closed panel is a completed interaction, not proof of inventory gain.
        start = self.clock.monotonic()
        clicks = 0
        next_click = start
        missing_since = uncertain_since = None
        consecutive = 0
        while self.clock.monotonic() - start < 65:
            view = self.read()
            now = self.clock.monotonic()
            if view.matches:
                missing_since = uncertain_since = None
                consecutive += 1
                if consecutive >= 2 and now >= next_click and not (self.plan.quick and clicks):
                    if clicks >= 10:
                        raise Halt("Panel stayed open after 10 clicks. Check inventory and bindings.")
                    self.check()
                    self.io.click()
                    clicks += 1
                    self.clicks += 1
                    self.say(f"Node {self.nodes+1} of {self.plan.nodes}  /  item click {clicks}")
                    consecutive = 0
                    next_click = self.clock.monotonic() + self.plan.delay
                    self.wait(0.35)
            else:
                consecutive = 0
                if view.gone:
                    uncertain_since = None
                    if missing_since is None:
                        missing_since = now
                    if now - missing_since >= 1.1:
                        if not clicks:
                            raise Halt("Panel closed before a verified click.")
                        return
                else:
                    missing_since = None
                    if uncertain_since is None:
                        uncertain_since = now
                    if now - uncertain_since >= 2.0:
                        raise Halt(f"Label changed. {view.describe()}. Check the selected row.")
            self.wait(0.14)
        raise Halt("Panel stayed open. Check Quick Gathering, inventory and the selected row.")

    def walk(self, leg):
        self.say(f"Following leg {(self.nodes-1) % len(self.plan.route) + 1} to node {self.nodes+1}.")
        self.wait(0.65)
        if not self.read().gone:
            raise Halt("Gathering window is still visible. Movement canceled.")
        for step in leg:
            self.check()
            try:
                for key in step.keys:
                    self.io.press(key)
                self.wait(step.seconds)
            finally:
                self.io.release()
        self.wait(0.6)

    def run(self):
        self.plan.validate()
        self.deadline = self.clock.monotonic() + 1800
        try:
            self.check()
            self.io.prepare()
            self.wait(0.4)
            while self.nodes < self.plan.nodes:
                if self.nodes and self.plan.mode == "route":
                    self.walk(self.plan.route[(self.nodes-1) % len(self.plan.route)])
                self.enter_node()
                self.say(f"Verified the panel and item at node {self.nodes+1}.")
                self.gather()
                self.nodes += 1
                self.say(f"Panel closed  /  {self.nodes} of {self.plan.nodes} nodes")
            self.say("Run complete. Check inventory for actual yield.")
        finally:
            self.io.release()
