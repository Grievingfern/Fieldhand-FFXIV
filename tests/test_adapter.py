"""Use isolated Windows API stand-ins. This test suite never sends real input."""
import ctypes as C
from contextlib import ExitStack
import threading
import unittest
from unittest.mock import patch

import windows_input as w
from engine import Halt, Patch, Plan, Runner, Sample, HEIGHT, WIDTH
from test_engine import Clock, sample, texture


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack()
        self.addCleanup(self.stack.close)
        self.sample=sample()
        self.origin=(75,90)
        self.game=w.Window(158,self.origin,self.sample.size)
        self.point=(0,0)
        self.stop=threading.Event()
        self.live=w.Live(self.game,self.sample,self.stop)
        self.clock=Clock()
        self.events=[]
        self.foreground=158
        self.cover=158
        self.size=self.sample.size
        self.frame={250:self.sample.header.pixels,390:self.sample.row.pixels}
        self.hold=False
        self.fake('game_in_front',lambda:self.foreground)
        self.fake('geometry',lambda hwnd:(self.origin,self.size))
        self.fake('at_point',lambda p:self.cover)
        self.fake('root_of',lambda hwnd,flag:hwnd)
        self.fake('stop_key',lambda:False)
        self.fake('cursor',lambda:self.point)
        self.fake('set_cursor',self.move)
        self.fake('gray_patch',self.grab)
        self.fake('down',lambda key:False)
        self.fake('send',self.capture_event)
        self.fake('time',self.clock)

    def fake(self,name,fn):
        self.stack.enter_context(patch.object(w,name,fn,create=True))

    def move(self,x,y):
        self.point=x,y
        return True

    def grab(self,x,y):
        return self.frame[y-self.origin[1]]

    def capture_event(self,event):
        if event.kind:
            self.events.append(("key",event.data.keyboard.scan,event.data.keyboard.flags))
        else:
            self.events.append(("mouse",self.point,event.data.mouse.flags))

    def test_input_abi(self):
        self.assertEqual(C.sizeof(w.Input),40 if C.sizeof(C.c_void_p)==8 else 28)
        self.assertEqual(C.sizeof(w.BitmapInfo),44)
        self.assertEqual(C.sizeof(w.Point),8)
        self.assertEqual(C.sizeof(w.Rect),16)

    def test_click_sequence(self):
        self.live.prepare()
        self.assertEqual(self.point,(675,340))
        self.live.click()
        self.assertEqual(self.events,[("mouse",(690,480),2),("mouse",(690,480),4)])
        self.assertEqual(self.point,(675,340))

    def test_overlay_blocks_row(self):
        self.cover=271
        with self.assertRaisesRegex(Halt,'overlay'):
            self.live.click()
        self.assertFalse(self.events)

    def test_resize_stops_before_input(self):
        self.size=(1280,720)
        with self.assertRaisesRegex(Halt,"resized"):
            self.live.press('W')
        self.assertFalse(self.events)

    def test_black_screen(self):
        self.frame={250:bytes(WIDTH*HEIGHT),390:bytes(WIDTH*HEIGHT)}
        with self.assertRaisesRegex(Halt,"blank"):
            self.live.click()
        self.assertFalse(self.events)

    def test_shift_after_hover(self):
        self.clock.callback=lambda:self.move(100,100)
        with self.assertRaisesRegex(Halt,"Cursor moved"):
            self.live.click()
        self.assertFalse(self.events)

    def test_change_after_hover(self):
        self.clock.callback=lambda:self.frame.update({390:texture(17)})
        with self.assertRaisesRegex(Halt,"hovered"):
            self.live.click()
        self.assertFalse(self.events)

    def test_lost_focus_after_mouse_down(self):
        def switch():
            if self.live.mouse_held:
                self.foreground=43
        self.clock.callback=switch
        with self.assertRaisesRegex(Halt,"lost focus"):
            self.live.click()
        self.assertFalse(self.live.mouse_held)
        self.assertEqual([e[-1] for e in self.events],[2,4])

    def test_release_scan_codes_after_loss(self):
        self.live.press('W')
        self.live.press('E')
        self.foreground=43
        with self.assertRaises(Halt):
            self.live.press('A')
        self.live.release()
        self.assertEqual(self.events,[("key",17,8),("key",18,8),("key",18,10),("key",17,10)])

    def test_stop_key(self):
        self.fake('stop_key',lambda:True)
        with self.assertRaisesRegex(Halt,"F9"):
            self.live.click()
        self.assertFalse(self.events)

    def test_modified_key_cancels(self):
        self.fake('down',lambda key:key==0x11)
        with self.assertRaisesRegex(Halt,"Ctrl"):
            self.live.press('F12')
        self.assertFalse(self.events)

    def test_saved_size_checked(self):
        different=w.Window(158,(0,0),(1280,720))
        with self.assertRaisesRegex(Halt,"Window size"):
            w.Live(different,self.sample,self.stop)

    def test_controller_with_adapter(self):
        # Both labels disappear after the third mouse release.
        def change_view():
            if len(self.events)==6 and not self.hold:
                self.frame={250:texture(40),390:texture(41)}
                self.hold=True
        self.clock.callback=change_view
        session=Runner(self.live,Plan(),lambda *args:None,self.stop,self.clock)
        session.run()
        self.assertEqual((session.nodes,session.clicks),(1,3))
        self.assertEqual(len(self.events),6)
        self.assertFalse(self.live.mouse_held)

    def test_patch_position_is_window_relative(self):
        self.point=(690,480)
        self.assertEqual(self.game.locate(),(615,390))
        self.assertEqual(self.game.sample((600,250),(615,390)),self.sample)

    def test_inaccessible_capture(self):
        self.fake('get_dc',lambda hwnd:None)
        self.stack.enter_context(patch.object(w,'gray_patch',REAL_GRAB))
        with self.assertRaisesRegex(Halt,"unavailable"):
            self.live.click()
        self.assertFalse(self.events)


REAL_GRAB=w.gray_patch
