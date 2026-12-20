import json
import random
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from engine import (WIDTH, HEIGHT, Halt, Plan, Runner, Teach, View, Patch, Sample,
                    parse_route, correlation)
from profiles import Profiles
from practice import Practice


class Clock:
    def __init__(self):
        self.now = 0
        self.callback = None

    def monotonic(self):
        return self.now

    def sleep(self, delta):
        self.now += delta
        if self.callback:
            self.callback()


def texture(seed):
    rng = random.Random(seed)
    return bytes(rng.choice([36, 38, 40, 60, 210]) for _ in range(WIDTH*HEIGHT))


def sample():
    return Sample((1920,1080), Patch(600,250,texture(1)), Patch(615,390,texture(2)))


class SessionTests(unittest.TestCase):
    def setup_run(self,plan=None):
        self.clock = Clock()
        self.stop = threading.Event()
        self.log = []
        plan = plan or Plan()
        self.io = Practice(plan,self.clock)
        self.runner = Runner(self.io,plan,lambda *x:self.log.append(x),self.stop,self.clock)

    def test_one_node(self):
        self.setup_run()
        self.runner.run()
        self.assertEqual(self.io.history,["click"]*3)
        self.assertEqual(self.runner.nodes,1)

    def test_quick(self):
        self.setup_run(Plan(quick=True))
        self.runner.run()
        self.assertEqual(self.io.history,["click"])

    def test_assist_manual_walk(self):
        self.setup_run(Plan(mode="manual",nodes=3))
        self.runner.run()
        self.assertEqual(self.runner.nodes,3)
        self.assertEqual(self.io.history,["click"]*9)

    def test_first_closed_and_new_bindings(self):
        self.setup_run(Plan(open_first=True,target="F3",confirm="F2"))
        self.runner.run()
        self.assertEqual(self.io.history[:3],["F3","F2","click"])

    def test_skip_target_if_already_open(self):
        self.setup_run(Plan(open_first=True))
        self.io.visible=True
        self.runner.run()
        self.assertEqual(self.io.history[0],"click")

    def test_repeat_path_honors_node_limit(self):
        self.setup_run(Plan(mode="route",nodes=4,route=parse_route("W 1.5, E 1\nSA 0.75"),quick=True))
        self.runner.run()
        self.assertEqual(self.runner.nodes,4)
        self.assertEqual(self.io.history,["click","W","E","F12","Num 0","click",
                       "S","A","F12","Num 0","click","W","E","F12","Num 0","click"])
        self.assertFalse(self.io.held)

    def test_wrong_item(self):
        self.setup_run(Plan(open_first=True))
        self.io.observe = lambda:View(1,0.24)
        with self.assertRaisesRegex(Halt,"Different material"):
            self.runner.run()
        self.assertFalse(self.io.history)

    def test_never_opened(self):
        self.setup_run()
        self.io.visible=False
        with self.assertRaisesRegex(Halt,"verify"):
            self.runner.run()
        self.assertFalse(self.io.history)

    def test_wrong_second_node_never_clicked(self):
        self.setup_run(Plan(mode="route",nodes=4,route=parse_route("W 1")))
        original = self.io.observe
        self.io.observe=lambda:View(1,.1) if "Num 0" in self.io.history else original()
        with self.assertRaisesRegex(Halt,"Different material"):
            self.runner.run()
        self.assertEqual(self.io.history,["click"]*3+["W","F12","Num 0"])

    def test_changed_row_mid_node(self):
        self.setup_run(Plan(mode="route",nodes=2,route=parse_route("W 1")))
        self.io.observe=lambda:View(1,0.15) if self.io.clicked else View(1,1)
        with self.assertRaisesRegex(Halt,"Label changed"):
            self.runner.run()
        self.assertEqual(self.io.history,["click"])
        self.assertEqual(self.runner.nodes,0)

    def test_flicker_does_not_complete(self):
        self.setup_run()
        raw=self.io.observe
        self.io.observe=lambda:View(0,0) if 1.2 < self.clock.now < 1.75 else raw()
        self.runner.run()
        self.assertEqual(self.runner.clicks,3)

    def test_stuck_panel_limits_clicks(self):
        self.setup_run()
        self.io.observe=lambda:View(1,1)
        self.io.click=lambda:self.io.history.append("click")
        with self.assertRaisesRegex(Halt,"10 clicks"):
            self.runner.run()
        self.assertEqual(self.runner.clicks,10)

    def test_quick_stuck_limit(self):
        self.setup_run(Plan(quick=True))
        self.io.observe=lambda:View(1,1)
        with self.assertRaisesRegex(Halt,"Panel stayed open"):
            self.runner.run()
        self.assertEqual(self.runner.clicks,1)

    def test_focus_lost_mid_walk(self):
        self.setup_run(Plan(mode="route",nodes=3,route=parse_route("WE 5")))
        def guard():
            if self.io.held:
                raise Halt("Lost focus")
        self.io.guard=guard
        with self.assertRaisesRegex(Halt,"Lost focus"):
            self.runner.run()
        self.assertEqual(self.io.held,[])
        self.assertNotIn("F12",self.io.history)

    def test_stop_during_movement(self):
        self.setup_run(Plan(mode="route",nodes=3,route=parse_route("WE 5")))
        self.clock.callback=lambda:self.stop.set() if self.io.held else None
        with self.assertRaisesRegex(Halt,"Stopped"):
            self.runner.run()
        self.assertEqual(self.io.held,[])
        self.assertEqual(self.io.history[-2:],["W","E"])

    def test_stop_mid_target(self):
        self.setup_run(Plan(open_first=True))
        self.clock.callback=lambda:self.stop.set() if self.io.held else None
        with self.assertRaisesRegex(Halt,"Stopped"):
            self.runner.run()
        self.assertEqual(self.io.held,[])
        self.assertEqual(self.io.history,["F12"])

    def test_timeout(self):
        self.setup_run()
        self.clock.callback=lambda:setattr(self.clock,"now",1900)
        with self.assertRaisesRegex(Halt,"30-minute"):
            self.runner.run()
        self.assertFalse(self.io.history)

    def test_invalid_plans(self):
        for plan in (Plan(mode='route',nodes=2),Plan(nodes=1000),
                     Plan(delay=float('nan')),Plan(delay=0),Plan(confirm="F12")):
            with self.subTest(plan=plan),self.assertRaises(ValueError):
                plan.validate()


class CalibrationTests(unittest.TestCase):
    def test_screen_matching(self):
        p,q=texture(1),texture(2)
        self.assertGreater(correlation(p,bytes(x//2+20 for x in p)),0.99)
        self.assertLess(correlation(p,q),0.1)
        self.assertEqual(correlation(p,bytes(len(p))),0)

    def test_sample_roundtrip(self):
        s=sample()
        self.assertEqual(s,Sample.load(s.save()))

    def test_invalid_patches(self):
        s=sample()
        for bad in (Patch(0,340,s.row.pixels),Patch(650,100,s.row.pixels),
                    Patch(700,450,s.header.pixels),Patch(620,390,bytes(WIDTH*HEIGHT))):
            with self.assertRaises(ValueError):
                Sample(s.size,s.header,bad).validate()

    def test_profile_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"settings.json"
            p=Profiles(path)
            p.current["route"]="W 1"
            p.current["sample"]=sample()
            p.job="Botanist"
            self.assertIsNone(p.current["sample"])
            p.current["route"]="E 3.2"
            p.selected[p.job]="Custom Wood"
            p.current["route"]="Q 1.5"
            self.assertTrue(p.save())
            q=Profiles(path)
            self.assertEqual(q.job,"Botanist")
            self.assertEqual(q.name,"Custom Wood")
            self.assertIsNone(q.current["sample"])
            self.assertEqual(q.current["route"],"Q 1.5")
            q.job="Miner"
            self.assertEqual(q.current["route"],"W 1")
            self.assertEqual(q.current["sample"],sample())

    def test_config_not_overwritten_on_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"settings.json"
            path.write_text('{"broken":true}')
            p=Profiles(path)
            self.assertTrue(p.warning)
            self.assertFalse(p.save())
            self.assertEqual(json.loads(path.read_text()),{"broken":True})


class RouteTests(unittest.TestCase):
    def test_walk(self):
        t=Teach(0)
        t.observe("W",0.25)
        t.observe("",1.25)
        self.assertTrue(t.mark(3))
        t.observe("WE",4)
        t.observe("E",6)
        t.observe("",6.5)
        self.assertEqual(t.finish(7),"W 1.00\nWE 2.00, E 0.50")

    def test_too_long(self):
        with self.assertRaises(Halt):
            Teach(0).observe("W",301)

    def test_invalid(self):
        for s in ("", "W 0.01", "W 100", "Z 1", "A -2", "- 1", "WS 1", "AA 1",
                  "W 10, W 20, E 19","F12 2", "W 1\n"*25):
            if s:
                with self.subTest(route=s),self.assertRaises(ValueError):
                    parse_route(s)
        self.assertEqual(parse_route(""),())

    def test_pause(self):
        s=parse_route(" w 1, - 0.5, WE 1.25  ")
        self.assertEqual([move.keys for move in s[0]],["W","","WE"])
