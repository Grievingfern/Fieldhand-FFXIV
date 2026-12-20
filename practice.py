"""Simulate gathering without reading the screen, moving the pointer or pressing keys."""
import time

from engine import View


class Accelerated:
    def __init__(self, speed=4):
        self.speed = speed

    def monotonic(self):
        return time.monotonic() * self.speed

    def sleep(self, seconds):
        time.sleep(seconds / self.speed)


class Practice:
    def __init__(self, plan, clock):
        self.plan, self.clock = plan, clock
        self.visible = not plan.open_first
        self.clicked = 0
        self.close_at = self.open_at = None
        self.history = []
        self.held = []

    def guard(self):
        pass

    def prepare(self):
        pass

    def observe(self):
        now = self.clock.monotonic()
        if self.close_at is not None and now >= self.close_at:
            self.close_at = None
            self.visible = False
            if self.plan.mode == "manual":
                self.open_at = now + 3
        if self.open_at is not None and now >= self.open_at:
            self.open_at = None
            self.visible = True
            self.clicked = 0
        return View(1, 1) if self.visible else View(0, 0)

    def click(self):
        if not self.visible:
            raise AssertionError("A click was attempted on a closed panel.")
        self.history.append("click")
        self.clicked += 1
        if self.plan.quick or self.clicked == 3:
            self.close_at = self.clock.monotonic() + (2.0 if self.plan.quick else 0.6)

    def press(self, key):
        self.history.append(key)
        self.held.append(key)
        if key == self.plan.confirm:
            self.open_at = self.clock.monotonic() + 0.5

    def release(self):
        self.held.clear()
