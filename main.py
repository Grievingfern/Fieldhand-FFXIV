"""Fieldhand – desktop controller for a private FFXIV client."""
from __future__ import annotations

import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from engine import HEIGHT, WIDTH, MAX_NODES, Halt, Plan, Runner, Teach, parse_route
from profiles import Profiles, MODES, valid_name
from practice import Accelerated, Practice
import windows_input as win

BG, CARD, BOX, LINE = "#10191e", "#19262c", "#0e191e", "#32434a"
TEXT, MUTED, ACCENT = "#f0f5ee", "#a6babd", "#97e3ba"
INK, SOFT, GOLD, RED = "#102a25", "#273940", "#f5ca84", "#ffa69a"
FACE = "Segoe UI" if win.WIN else "Liberation Sans"
MONO = "Consolas" if win.WIN else "DejaVu Sans Mono"


class App:
    def __init__(self, root, profiles=None):
        self.root = root
        self.data = profiles or Profiles()
        self.bus = queue.Queue()
        self.stop = threading.Event()
        self.stage = "idle"
        self.worker = self.teach = self.pending = self.modal = None
        self.chords = set()
        self.closing = False
        self.widgets, self.thumbs = [], []
        self.run_mode = tk.StringVar(value="One node")
        self.limit = tk.StringVar(value="1")
        self.quick = tk.BooleanVar()
        self.auto_open = tk.BooleanVar()
        self.material = tk.StringVar(value=self.data.name)
        self.state = tk.StringVar(value="Ready")
        self.stats = tk.StringVar(value="0 nodes     0 clicks")
        self.scale = min(1.8, max(1, root.winfo_fpixels("1i") / 96),
                         root.winfo_screenwidth()/960, (root.winfo_screenheight()-85)/698)
        self.scale = max(0.74, self.scale)
        self.p = lambda x: round(x*self.scale)
        self.f = lambda n=14, bold=False, mono=False: (
            MONO if mono else FACE, -self.p(n), "bold" if bold else "normal")
        root.title("Fieldhand  ·  FFXIV gathering")
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        root.bind("<Escape>", lambda _: self.cancel() if not self.modal else None)
        root.bind("<F9>", lambda _: self.cancel())
        self.style()
        self.layout()
        self.load_material()
        self.log("Choose a material and teach both labels in the game, or try Practice.", ACCENT)
        if not win.WIN:
            self.log("Practice only here. Live control needs Windows.", GOLD)
        if self.data.warning:
            self.log(self.data.warning, RED)
        self.root.update_idletasks()
        root.minsize(self.p(892), root.winfo_reqheight())
        root.geometry(f"{max(root.winfo_reqwidth(), self.p(914))}x{root.winfo_reqheight()}")
        self.poll_id = root.after(25, self.poll)

    def style(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure("TCombobox", fieldbackground=BOX, background=BOX, foreground=TEXT,
                    arrowcolor=MUTED, arrowsize=self.p(13), bordercolor=LINE,
                    lightcolor=BOX, darkcolor=BOX, padding=self.p(7))
        s.map("TCombobox", fieldbackground=[("readonly", BOX), ("disabled", BOX)],
              foreground=[("disabled", "#64787e"), ("readonly", TEXT)],
              background=[("active", SOFT)], bordercolor=[("focus", ACCENT)],
              selectbackground=[("readonly", BOX)], selectforeground=[("readonly", TEXT)])
        self.root.option_add("*TCombobox*Listbox.font", self.f())
        self.root.option_add("*TCombobox*Listbox.background", BOX)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", INK)

    def frame(self, parent, color=CARD, **kw):
        return tk.Frame(parent, bg=color, **kw)

    def label(self, parent, text="", size=14, color=TEXT, bold=False, mono=False, **kw):
        return tk.Label(parent, text=text, bg=parent["bg"], fg=color, font=self.f(size, bold, mono),
                        padx=0, pady=0, anchor="w", justify="left", **kw)

    def button(self, parent, text, command, bg=SOFT, fg=TEXT, size=14, pad=8, remember=True):
        b = tk.Button(parent, text=text, command=command, bg=bg, fg=fg, activebackground=LINE,
                      activeforeground=TEXT, font=self.f(size, True), relief="flat", bd=0,
                      disabledforeground="#72878b", cursor="hand2", padx=self.p(12), pady=self.p(pad),
                      highlightthickness=0, default="disabled")
        if remember:
            self.widgets.append(b)
        return b

    def combo(self, parent, var, values, width=14, remember=True):
        c = ttk.Combobox(parent, textvariable=var, values=values, font=self.f(), state="readonly",
                         width=width, height=12)
        c.bind("<<ComboboxSelected>>", lambda e: e.widget.selection_clear())
        if remember:
            self.widgets.append(c)
        return c

    def draw_emblem(self, parent):
        p = self.p
        canvas = tk.Canvas(parent, width=p(46), height=p(46), bg=BG, bd=0, highlightthickness=0)
        def shape(col, *pts):
            canvas.create_polygon(*[p(n) for n in pts], fill=col)
        shape("#23443b", 23,0,44,12,44,34,23,46,2,34,2,12)
        shape("#56b68c", 22,38,10,26,9,17,18,21,23,29)
        shape(ACCENT, 22,38,24,23,37,14,35,27)
        shape(GOLD, 19,16,23,7,27,16,23,22)
        canvas.pack(side="left", padx=(0,p(12)))

    def layout(self):
        p = self.p
        shell = self.frame(self.root, BG)
        shell.pack(fill="both", expand=True, padx=p(24), pady=p(18))
        bar = self.frame(shell, BG)
        bar.pack(fill="x", pady=(0,p(16)))
        self.draw_emblem(bar)
        brand = self.frame(bar, BG)
        brand.pack(side="left")
        self.label(brand, "Fieldhand", 25, TEXT, True).pack(anchor="w")
        self.label(brand, "FFXIV   /   GATHERING", 11, MUTED, True, True).pack(anchor="w")
        self.button(bar, "Guide", self.guide, size=13, pad=7).pack(side="right")
        self.button(bar, "Bindings", self.bindings, size=13, pad=7).pack(side="right", padx=p(8))
        self.status = self.label(bar, size=14, color=ACCENT, bold=True, textvariable=self.state)
        self.status.pack(side="right", padx=p(16))
        cards = self.frame(shell, BG)
        cards.pack(fill="x")
        cards.columnconfigure(0, weight=1, uniform="card")
        cards.columnconfigure(1, weight=1, uniform="card")
        panels = []
        for i in (0, 1):
            card = self.frame(cards, padx=p(18), pady=p(16))
            card.grid(row=0, column=i, sticky="nsew", padx=(0,p(7)) if not i else (p(7),0))
            panels.append(card)
        left, right = panels
        self.label(left, "Gathering profile", 19, TEXT, True).pack(fill="x")
        jobs = self.frame(left)
        jobs.pack(fill="x", pady=(p(12),p(14)))
        self.jobs = {}
        for i, job in enumerate(self.data.items):
            jobs.columnconfigure(i, weight=1, uniform="job")
            b = self.button(jobs, job, lambda j=job: self.choose_job(j), pad=7)
            b.grid(row=0, column=i, sticky="ew", padx=(0,p(4)) if not i else (p(4),0))
            self.jobs[job] = b
        self.label(left, "Material", 13, MUTED, True).pack(fill="x")
        row = self.frame(left)
        row.pack(fill="x", pady=(p(5),0))
        self.button(row, "+  New", self.add_item, size=13, pad=7).pack(side="right", padx=(p(8),0))
        self.selector = self.combo(row, self.material, ())
        self.selector.pack(side="left", fill="x", expand=True)
        self.selector.bind("<<ComboboxSelected>>", self.choose_item, add="+")
        self.hint = self.label(left, size=12, color=GOLD)
        self.hint.pack(fill="x", pady=(p(6),p(14)))
        line = self.frame(left)
        line.pack(fill="x")
        self.label(line,"Node limit",13,MUTED,True, width=10).pack(side="right",padx=(p(4),0))
        self.label(line,"Run mode",13,MUTED,True).pack(side="left")
        line = self.frame(left)
        line.pack(fill="x",pady=(p(5),p(6)))
        self.count_box = self.combo(line,self.limit,list(range(1,MAX_NODES+1)),6)
        self.count_box.pack(side="right", padx=(p(10),0))
        self.mode_box = self.combo(line,self.run_mode,list(MODES),14)
        self.mode_box.pack(side="left",fill="x",expand=True)
        self.mode_box.bind("<<ComboboxSelected>>", lambda e: self.mode_changed(), add="+")
        self.route_button = self.button(left, "Edit route", self.routes, CARD, ACCENT, 13, 3)
        self.route_button.configure(anchor="w", padx=0)
        self.route_button.pack(fill="x",pady=(0,p(5)))
        for text, var in (("Quick Gathering is on in game", self.quick),
                          ("Target and open the first node", self.auto_open)):
            cb = tk.Checkbutton(left, text=text, variable=var, bg=CARD, fg=TEXT, selectcolor=BOX,
                                activebackground=CARD, activeforeground=ACCENT, bd=0, relief="flat",
                                highlightthickness=0, font=self.f(14), anchor="w", cursor="hand2")
            cb.pack(fill="x",pady=p(2))
            self.widgets.append(cb)
        title = self.frame(right)
        title.pack(fill="x")
        self.clear_ref = self.button(title, "Clear", self.clear_capture, CARD, MUTED, 13, 2)
        self.clear_ref.pack(side="right")
        self.label(title, "Screen calibration", 19, TEXT, True).pack(side="left")
        self.label(right,"Open a node. Point at the middle of each label\nand press its shortcut in the game.",14,MUTED).pack(
            fill="x",pady=(p(10),p(12)))
        self.samples = []
        for heading, chord in (("1    Gathering title", "Ctrl + F6"), ("2    Material name", "Ctrl + F7")):
            block = self.frame(right, BOX, padx=p(12), pady=p(9))
            block.pack(fill="x", pady=(0,p(7)))
            top = self.frame(block, BOX)
            top.pack(fill="x")
            self.label(top, chord, 12, GOLD, True, True).pack(side="right")
            self.label(top, heading, 14, TEXT, True).pack(side="left")
            bottom = self.frame(block, BOX, height=p(24))
            bottom.pack(fill="x",pady=(p(4),0))
            bottom.pack_propagate(False)
            preview = self.label(bottom,"Waiting for capture",13,MUTED)
            preview.pack(side="left",fill="y")
            xy = self.label(bottom, size=11, color=MUTED, mono=True)
            xy.pack(side="right",fill="y")
            self.samples.append((preview,xy))
        self.label(right, "Ctrl + F5    Check both labels without clicking",13,ACCENT,True).pack(
            fill="x",pady=(p(5),p(8)))
        self.frame(right,LINE,height=1).pack(fill="x",pady=(0,p(9)))
        self.capture_state = self.label(right, size=13, color=MUTED, wraplength=p(360))
        self.capture_state.pack(fill="x")
        controls = self.frame(shell, BG)
        controls.pack(fill="x",pady=p(14))
        for i, (name, cmd, bg, fg, keep) in enumerate((
            ("Practice", self.practice, SOFT, TEXT, True),
            ("Start in 5s    /    Ctrl + F8 in game", self.countdown, ACCENT, INK, True),
            ("Stop    /    F9", self.cancel, "#442b2d", RED, False))):
            controls.columnconfigure(i, weight=(1,2,1)[i], uniform="buttons")
            btn = self.button(controls,name,cmd,bg,fg,15,11,keep)
            btn.grid(row=0,column=i,sticky="ew",padx=(0,p(10)) if i!=2 else 0)
            if i==1:
                self.start_btn = btn
            if i==0:
                self.practice_btn = btn
        history = self.frame(shell, CARD,padx=p(16),pady=p(12))
        history.pack(fill="both",expand=True)
        line = self.frame(history)
        line.pack(fill="x",pady=(0,p(6)))
        self.label(line,"Session log",15,TEXT,True).pack(side="left")
        self.label(line,size=12,color=MUTED,mono=True,textvariable=self.stats).pack(side="right")
        self.console = tk.Text(history,height=4,width=15,wrap="word",font=self.f(12,False,True),
                               bg=CARD,fg=MUTED,selectbackground=SOFT,state="disabled",bd=0,
                               spacing1=p(3),highlightthickness=0)
        self.console.pack(fill="both",expand=True)
        for color in (MUTED, GOLD, RED, ACCENT, TEXT):
            self.console.tag_configure(color, foreground=color)

    def log(self, text, color=MUTED):
        box = self.console
        box.configure(state="normal")
        if box.index("end-1c") != "1.0":
            box.insert("end","\n")
        box.insert("end",time.strftime("%H:%M:%S")+"   ",MUTED)
        box.insert("end",text,color)
        if int(box.index("end-1c").split(".")[0]) > 240:
            box.delete("1.0","2.0")
        box.see("end")
        box.configure(state="disabled")

    def change(self, stage, label="Ready", color=ACCENT):
        self.stage = stage
        self.state.set(label)
        self.status.configure(fg=color)
        for item in self.widgets:
            state = "readonly" if isinstance(item,ttk.Combobox) else "normal"
            item.configure(state=state if stage=="idle" else "disabled")
        self.refresh()

    def refresh(self):
        profile = self.data.current
        legs = len(parse_route(profile["route"]))
        info = (f"{legs} leg" + ("s" if legs != 1 else "")) if legs else "no legs saved"
        self.route_button.configure(text=f"Edit route   /   {info}")
        if self.stage == "idle":
            if self.run_mode.get() == "One node":
                self.count_box.configure(state="disabled")
            available = bool(profile["sample"]) and win.WIN and self.pending is None
            self.start_btn.configure(state="normal" if available else "disabled",
                                     bg=ACCENT if available else SOFT)
            self.clear_ref.configure(state="normal" if profile["sample"] or self.pending else "disabled")
        self.thumbs.clear()
        sample = profile["sample"]
        for i, (preview,xy) in enumerate(self.samples):
            if self.pending or not sample:
                marked = self.pending and i==0
                preview.configure(text="Position marked" if marked else "Waiting for capture",
                                  image="",fg=ACCENT if marked else MUTED)
                xy.configure(text="")
            else:
                piece = sample.row if i else sample.header
                ppm = f"P6\n{WIDTH} {HEIGHT}\n255\n".encode() + b"".join(
                    bytes((v,v,v)) for v in piece.pixels)
                thumb = tk.PhotoImage(data=ppm,format="PPM")
                self.thumbs.append(thumb)
                preview.configure(text="",image=thumb)
                xy.configure(text=f"x {piece.x}   y {piece.y}")
        if self.pending:
            note = "Now point to the material name and press Ctrl + F7."
        elif sample:
            note = "Labels saved. If the window or row moved, teach both again before starting."
        else:
            note = "Practice uses simulated nodes. Live runs unlock after both labels are captured."
        self.capture_state.configure(text=note,fg=ACCENT if sample and not self.pending else MUTED)

    def persist(self):
        try:
            if not self.data.save():
                self.log("Changes kept in memory only. Check the settings file.",GOLD)
        except OSError as err:
            self.log(f"Could not save settings. {err}",RED)

    def load_material(self):
        self.pending = None
        for job, button in self.jobs.items():
            active = job == self.data.job
            button.configure(bg="#285043" if active else SOFT,fg=ACCENT if active else MUTED)
        self.selector.configure(values=self.data.names())
        self.material.set(self.data.name)
        self.hint.configure(text=self.data.hint())
        self.run_mode.set("One node")
        self.limit.set("1")
        self.quick.set(False)
        self.auto_open.set(False)
        self.refresh()

    def choose_job(self, job):
        if self.data.job != job:
            self.data.job = job
            self.load_material()
            self.persist()

    def choose_item(self, event=None):
        self.data.selected[self.data.job] = self.material.get()
        self.load_material()
        self.persist()

    def mode_changed(self):
        if self.run_mode.get() == "One node":
            self.limit.set("1")
        elif self.run_mode.get()=="Follow a route":
            self.limit.set(str(max(2,len(parse_route(self.data.current["route"]))+1)))
        else:
            self.limit.set("3")
        self.count_box.configure(state="readonly")
        self.refresh()

    def clear_capture(self):
        if self.pending:
            self.pending = None
            self.log("Canceled capture. Previous labels kept.")
        elif messagebox.askyesno("Clear labels",f"Forget both screen samples for {self.data.name}?",parent=self.root):
            self.data.current["sample"] = None
            self.persist()
            self.log("Removed both saved labels.")
        self.refresh()

    def dialog(self, title, width=530):
        d = tk.Toplevel(self.root, bg=CARD)
        d.title(f"Fieldhand  /  {title}")
        d.transient(self.root)
        d.resizable(False,False)
        self.modal = d
        content = self.frame(d,padx=self.p(22),pady=self.p(19))
        content.pack(fill="both",expand=True)
        self.label(content,title,20,TEXT,True).pack(fill="x",pady=(0,self.p(10)))
        def dismiss(*_):
            self.modal = None
            d.destroy()
        d.protocol("WM_DELETE_WINDOW",dismiss)
        d.bind("<Escape>",dismiss)
        d.geometry(f"+{self.root.winfo_rootx()+self.p(60)}+{self.root.winfo_rooty()+self.p(35)}")
        d.minsize(self.p(width),1)
        d.grab_set()
        return content,dismiss

    def add_item(self):
        form, close = self.dialog("New material",380)
        name = tk.Entry(form,width=36,relief="flat",font=self.f(),bg=BOX,fg=TEXT,insertbackground=TEXT)
        name.pack(fill="x",ipady=self.p(9))
        name.focus_set()
        self.label(form,"Use the name shown in your gathering log.",13,MUTED).pack(fill="x",pady=self.p(9))
        def save(*_):
            text = name.get().strip()
            if not valid_name(text):
                return messagebox.showerror("Material","Enter a name with 1 to 42 characters.",parent=self.modal)
            text = next((n for n in self.data.names() if text.casefold()==n.casefold()),text)
            self.material.set(text)
            self.choose_item()
            close()
        name.bind("<Return>",save)
        self.button(form,"Use material",save,ACCENT,INK,remember=False).pack(anchor="e")

    def bindings(self):
        form,close = self.dialog("Bindings and timing",405)
        p = self.p
        t, c = tk.StringVar(value=self.data.target),tk.StringVar(value=self.data.confirm)
        delay = tk.StringVar(value=str(self.data.delay))
        for name,var in (("Nearest NPC or object",t),("Confirm",c),("Seconds between clicks",delay)):
            row = self.frame(form)
            row.pack(fill="x",pady=p(6))
            self.label(row,name,14).pack(side="left")
            if var is delay:
                field = tk.Entry(row,textvariable=var,bg=BOX,fg=TEXT,insertbackground=TEXT,
                                 bd=0,font=self.f(),width=12,justify="center")
                field.pack(side="right",ipady=p(8))
            else:
                self.combo(row,var,win.BINDINGS,9,False).pack(side="right")
        self.label(form,"Match your client bindings. Turn Num Lock on for\nkeypad bindings. Click interval applies to manual\ngathering attempts only. Range 1.8 to 10 seconds.",13,MUTED).pack(
            fill="x",pady=p(10))
        def save():
            try:
                v = float(delay.get())
                Plan(target=t.get(),confirm=c.get(),delay=v).validate()
            except ValueError as err:
                return messagebox.showerror("Bindings",str(err),parent=self.modal)
            self.data.target, self.data.confirm, self.data.delay = t.get(),c.get(),v
            self.persist()
            self.log("Updated target, confirm and click timing.")
            close()
        self.button(form,"Save bindings",save,ACCENT,INK,remember=False).pack(anchor="e")

    def routes(self):
        form,close = self.dialog("Route for "+self.data.name,570)
        p = self.p
        for title,copy in (
            ("Teach by walking",
             "Close this dialog. In game, stand at your first node with the panel closed. "
             "Press Ctrl + F10 to start, walk with W A S D Q E, then release the keys. "
             "Press Ctrl + F11 at each stop. Ctrl + F10 finishes and saves. F9 discards."),
            ("Edit by hand",
             "One line moves to the next node. Use seconds, for example W 1.50, E 0.75 "
             "or WE 0.60 for a diagonal. A dash adds a pause, as in - 0.50. "
             "Leave the field empty to clear the route.")):
            self.label(form,title,14,ACCENT,True).pack(fill="x")
            self.label(form,copy,14,MUTED,wraplength=p(532)).pack(fill="x",pady=(p(4),p(11)))
        box = tk.Text(form,height=7,width=49,wrap="none",font=self.f(14,False,True),bg=BOX,fg=TEXT,
                      insertbackground=TEXT,bd=0,padx=p(10),pady=p(9),undo=True)
        box.pack(fill="x")
        box.insert("1.0",self.data.current["route"])
        self.label(form, "Timed movement can drift. A higher limit than the first node plus the "
                   "number of lines repeats the path. Only repeat a closed loop.",13,GOLD,wraplength=p(522)).pack(
                       fill="x",pady=p(11))
        def save():
            route = box.get("1.0","end-1c").strip()
            try:
                parse_route(route)
            except ValueError as err:
                return messagebox.showerror("Check route",str(err),parent=self.modal)
            self.save_route(route)
            close()
        row = self.frame(form)
        row.pack(fill="x")
        self.button(row,"Save route",save,ACCENT,INK,remember=False).pack(side="right")
        self.button(row,"Cancel",close,remember=False).pack(side="right",padx=p(9))

    def save_route(self,text):
        self.data.current["route"] = text
        self.run_mode.set("Follow a route" if text else "One node")
        self.mode_changed()
        self.persist()
        self.log("Route saved. Return to its starting point and heading." if text else "Route cleared.",ACCENT)

    def guide(self):
        form,close = self.dialog("First run",570)
        for title,copy in (
            ("1    Pick a profile", "Choose Miner or Botanist and the material. Equip the same job in "
             "game. Practice runs the controller against simulated panels with no live input."),
            ("2    Show the game labels", "Use borderless or windowed mode. Open a regular node. "
             "Point at the stable title text above the items and press Ctrl + F6. Point at the "
             "material's name, press Ctrl + F7 and let the pointer move away. Check both previews."),
            ("3    Check and gather", "With the pointer off the row, press Ctrl + F5 to verify the open panel. "
             "If Quick Gathering is enabled in the game, check the same option here. Close chat. "
             "Press Ctrl + F8 in game and release both keys. F9, Esc or losing focus stops a live run."),
            ("4    Add more nodes", "Choose 'I move between nodes' to walk and open each panel yourself. "
             "Choose 'Follow a route' for timed movement and automatic targeting. Open Edit route "
             "to teach a path. Start with two nearby nodes in an empty area."),
            ("What the bot can see", "It compares two small pictures at fixed positions. It cannot read "
             "item names, inventory, terrain or server responses. Recalibrate if your layout changes. "
             "See README.txt for troubleshooting.")):
            self.label(form,title,14,ACCENT,True).pack(fill="x")
            self.label(form,copy,14,MUTED,wraplength=self.p(526)).pack(fill="x",pady=(self.p(4),self.p(13)))
        self.button(form,"Got it",close,ACCENT,INK,remember=False).pack(anchor="e")

    def plan(self):
        d = self.data
        mode = MODES[self.run_mode.get()]
        plan = Plan(mode=mode,nodes=int(self.limit.get()),quick=self.quick.get(),
                    route=parse_route(d.current["route"]) if mode=="route" else (),
                    open_first=self.auto_open.get(),delay=d.delay,target=d.target,confirm=d.confirm)
        plan.validate()
        return plan

    def practice(self):
        try:
            self.begin(self.plan(),None)
        except (ValueError,Halt) as err:
            self.log(str(err),RED)

    def countdown(self,instant=False):
        try:
            if self.pending or not self.data.current["sample"]:
                raise Halt("Teach both labels before starting.")
            self.next_plan = self.plan()
            self.target_window = win.Window.bind() if instant else None
            self.start_at = time.monotonic() + (0.65 if instant else 5)
            self.stop.clear()
            self.change("count","Starting…",GOLD)
            self.log("Release Ctrl + F8." if instant else "Focus the game within 5 seconds. F9 cancels.",GOLD)
        except (Halt,ValueError) as err:
            self.log(str(err),RED)

    def begin(self,plan,window):
        self.stop.clear()
        practice = window is None
        clock = Accelerated() if practice else time
        io = Practice(plan,clock) if practice else win.Live(window,self.data.current["sample"],self.stop)
        self.change("running","Practice" if practice else "Gathering", GOLD if practice else ACCENT)
        self.stats.set("0 nodes     0 clicks")
        self.log(("Practice  /  simulated only" if practice else "Live input")+
                 f"  /  {self.data.job}  /  {self.data.name}  /  {plan.nodes} node(s)",ACCENT)
        def report(msg,n,c):
            if practice and msg.startswith("Run complete"):
                msg = "Practice complete. All actions were simulated."
            self.bus.put(("msg",msg,n,c))
        def work():
            try:
                Runner(io,plan,report,self.stop,clock).run()
            except Halt as err:
                self.bus.put(("end",str(err)))
            except Exception as err:
                self.bus.put(("end",f"Run stopped. {type(err).__name__}  {err}"))
            else:
                self.bus.put(("end",None))
        self.worker = threading.Thread(target=work,name="Fieldhand session",daemon=False)
        self.worker.start()

    def idle_hotkey(self, key):
        game = win.Window.bind()
        if key == 6:
            self.pending = game,game.locate()
            self.log("Title position marked. Point at the material name and press Ctrl + F7.",GOLD)
            self.refresh()
            self.beep()
        elif key == 7:
            if not self.pending or self.pending[0] != game:
                raise Halt("Mark the panel title first with Ctrl + F6.")
            self.item_position = game.locate()
            game.park(self.pending[1])
            self.capture_at = time.monotonic() + 0.7
            self.change("capture","Capturing…",GOLD)
        elif key == 5:
            if self.pending or not self.data.current["sample"]:
                raise Halt("Teach both labels first.")
            source = win.Live(game,self.data.current["sample"],threading.Event())
            view = source.observe()
            self.log(view.describe()+("   Match. No click sent." if view.matches else "   No match. Recheck labels."),
                     ACCENT if view.matches else RED)
            self.beep(view.matches)
        elif key == 8:
            self.countdown(True)
        elif key == 10:
            if self.pending:
                raise Halt("Finish or clear your pending capture first.")
            self.teach = Teach(time.monotonic())
            self.teach_window = game
            self.change("teach","Teaching route",GOLD)
            self.log("Walk with W A S D Q E. Ctrl + F11 marks a stop. Ctrl + F10 saves. F9 cancels.",GOLD)
            self.beep()

    def beep(self,ok=True):
        if win.WIN:
            import winsound
            try:
                winsound.MessageBeep(winsound.MB_OK if ok else winsound.MB_ICONEXCLAMATION)
            except RuntimeError:
                pass

    def cancel(self):
        if self.stage=="running":
            self.stop.set()
        elif self.stage!="idle":
            self.teach = None
            self.change("idle","Stopped",GOLD)
            self.log("Canceled. No further actions queued.",GOLD)
        elif self.pending:
            self.pending=None
            self.refresh()
            self.log("Pending capture canceled.")

    def tick(self):
        now = time.monotonic()
        while not self.bus.empty():
            event = self.bus.get_nowait()
            if event[0]=="msg":
                _,msg,n,c = event
                self.log(msg)
                self.stats.set(f"{n} node{'s' if n!=1 else ''}     {c} click{'s' if c!=1 else ''}")
            else:
                if event[1]:
                    self.log(event[1],GOLD)
                self.change("idle","Stopped" if event[1] else "Complete",GOLD if event[1] else ACCENT)
                self.worker = None
                self.beep(not bool(event[1]))
        if not win.WIN or self.modal or self.closing:
            return
        if self.stage=="running":
            if win.stop_key():
                self.stop.set()
            return
        if win.stop_key() and (self.stage!="idle" or self.pending):
            self.cancel()
            return
        held = win.control_chords()
        if held and not win.game_in_front():
            held.clear()
        fresh = held - self.chords
        self.chords = held
        if self.stage=="count":
            if self.target_window:
                self.target_window.guard()
            if now>=self.start_at:
                self.begin(self.next_plan,self.target_window or win.Window.bind())
            else:
                self.state.set(f"Starting in {int(self.start_at-now)+1}s")
        elif self.stage=="capture":
            window,heading = self.pending
            window.guard()
            if now>=self.capture_at:
                result = window.sample(heading,self.item_position)
                self.data.current["sample"] = result
                self.pending=None
                self.persist()
                self.change("idle","Calibrated")
                self.log(f"Captured both labels for {self.data.name}. Ctrl + F5 checks them.",ACCENT)
                self.beep()
        elif self.stage=="teach":
            self.teach_window.guard()
            keys = win.movement_keys()
            self.teach.observe(keys,now)
            if fresh.intersection((10,11)):
                if keys:
                    self.log("Release movement keys before marking or finishing.",GOLD)
                elif 10 in fresh:
                    path = self.teach.finish(now)
                    self.teach = None
                    self.change("idle")
                    self.save_route(path)
                    self.beep()
                elif self.teach.mark(now):
                    self.log(f"Saved leg {len(self.teach.lines)} in the new route.",ACCENT)
                    self.beep()
        elif self.stage=="idle" and len(fresh)==1:
            self.idle_hotkey(fresh.pop())

    def poll(self):
        if self.closing and (not self.worker or not self.worker.is_alive()):
            self.root.destroy()
            return
        try:
            self.tick()
        except Exception as err:
            self.stop.set()
            self.teach=None
            if self.stage != "running":
                self.change("idle","Check setup",GOLD)
            self.log(str(err) or type(err).__name__,RED)
            self.beep(False)
        self.poll_id=self.root.after(20,self.poll)

    def quit(self):
        if not self.closing:
            self.closing=True
            self.stop.set()
            self.root.withdraw()


def main():
    if "--practice" in sys.argv:
        win.WIN = False
    win.dpi_aware()
    root=tk.Tk()
    app=App(root)
    try:
        root.mainloop()
    finally:
        app.stop.set()
        if app.worker:
            app.worker.join(timeout=2)


if __name__=="__main__":
    main()
