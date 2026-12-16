"""Живой RTL-SDR в том же окне VGA Studio."""
from __future__ import annotations

import math
import queue
import shutil
import tkinter as tk
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from tkinter import filedialog, ttk

import numpy as np
from PIL import Image, ImageTk
from vga_capture.radio import ROOT, SAMPLE_RATE, Receiver, Tuning


class LiveRadio:
    def __init__(self, panel, app):
        self.app = app
        self.rx = None
        self.latest = None
        self.water = deque(maxlen=75)
        self.photo = None
        self.error = False
        self.freq = tk.StringVar(value="100.100")
        self.step = tk.StringVar(value="100")
        self.gain = tk.StringVar(value="Авто")
        self.ppm = tk.StringVar(value="0")
        self.mode = tk.StringVar(value="Без звука")
        self.status = tk.StringVar(value="Подключи RTL-SDR или открой демо.")
        self.rec = tk.StringVar(value="")
        self.current = tk.StringVar(value="1.152 MS/s  /  RTL-SDR  /  только приём")
        self.render_freq = None

        def row():
            bar = tk.Frame(panel, bg="#151e2a")
            bar.pack(fill="x", padx=10, pady=4)
            return bar

        def label(bar, value):
            app.label(bar, value, size=9, fg="#a0b3c7").pack(side="left", padx=(2,4))

        def entry(bar, var, width):
            field = ttk.Entry(bar, textvariable=var, width=width)
            field.pack(side="left", padx=(0,5))
            field.bind("<Return>", lambda _e: self.apply())

        def button(bar, name, callback):
            b = app.button(bar, name, callback)
            b.pack(side="left", padx=(0,4))
            return b

        def select(bar, var, values, width):
            widget = ttk.Combobox(bar, textvariable=var, values=values, width=width, state="readonly")
            widget.pack(side="left", padx=(0,5))
            return widget

        bar = row()
        self.go = button(bar,"RTL-SDR ▶",lambda: self.start(False))
        self.demo = button(bar,"Демо",lambda: self.start(True))
        self.stop_btn = button(bar,"Стоп", self.stop)
        self.stop_btn.configure(state="disabled")
        button(bar,"WinUSB / Zadig",self.driver_export)
        label(bar,"Режим")
        select(bar,self.mode,("Без звука","WFM","NFM","AM"),9).bind("<<ComboboxSelected>>",lambda _e:self.send("mode",self.mode.get()))
        bar = row()
        label(bar,"МГц")
        entry(bar,self.freq,10)
        button(bar,"←",lambda:self.move(-1))
        button(bar,"→",lambda:self.move(1))
        label(bar,"Шаг кГц")
        select(bar,self.step,("1","5","10","12.5","25","50","100","200","1000"),5)
        button(bar,"Настроить",self.apply)
        bar = row()
        label(bar,"Усиление, дБ")
        entry(bar,self.gain,6)
        label(bar,"PPM")
        entry(bar,self.ppm,4)
        button(bar,"Применить",self.apply)
        label(bar,"Громкость")
        ttk.Scale(bar,from_=0,to=1,value=0.35,length=73,command=self.set_volume).pack(side="left")
        self.volume = 0.35
        bar = row()
        button(bar,"Записать I/Q",self.record)
        button(bar,"Стоп записи",lambda:self.send("record",None))
        app.label(bar,var=self.rec,size=8).pack(side="left",padx=6)
        self.canvas = tk.Canvas(panel,bg="#080d14",highlightthickness=0)
        self.canvas.pack(fill="both",expand=True,padx=10,pady=3)
        self.canvas.bind("<Configure>",lambda _e:self.draw())
        self.canvas.bind("<Button-1>",self.clicked)
        self.canvas.bind("<MouseWheel>",lambda e:self.move(1 if e.delta>0 else -1))
        app.label(panel,var=self.current,size=9,fg="#60dfc4",anchor="w").pack(fill="x",padx=10)
        app.label(panel,var=self.status,size=9,anchor="w",wraplength=675,justify="left").pack(fill="x",padx=10,pady=(2,8))
        self.panel = panel
        self.panel.after(80,self.poll)

    def value(self):
        hz = round(float(self.freq.get().replace(",",".")) * 1e6)
        ppm = int(self.ppm.get())
        raw = self.gain.get().strip()
        gain = None if raw.casefold() in ("авто","auto","") else float(raw.replace(",","."))
        if not 24_000_000 <= hz <= 1_766_000_000 or abs(ppm) > 200 or (
                gain is not None and (not math.isfinite(gain) or not 0 <= gain <= 49.6)):
            raise ValueError("Для типового R820T2: 24–1766 МГц, −200…200 ppm, усиление «Авто» или 0–49.6 дБ.")
        return Tuning(hz,gain,ppm)

    def apply(self):
        try:
            value = self.value()
            self.freq.set(f"{value.hz/1e6:.6f}".rstrip("0").rstrip("."))
            self.send("tune",value)
            return True
        except (ValueError,OverflowError) as e:
            self.status.set(f"Проверь настройки: {e}")
            return False

    def move(self,direction):
        try:
            before=self.value().hz
            after=before+direction*round(float(self.step.get())*1000)
            if 24_000_000 <= after <= 1_766_000_000:
                self.freq.set(f"{after/1e6:.6f}")
                self.apply()
        except (ValueError,OverflowError) as e:
            self.status.set(str(e))

    def clicked(self,e):
        if self.rx is None or self.render_freq is None:
            return
        left,right=47,self.canvas.winfo_width()-15
        if left <= e.x <= right and right > left:
            hz=self.render_freq+round((e.x-left)/(right-left)*SAMPLE_RATE-SAMPLE_RATE/2)
            if 24_000_000 <= hz <= 1_766_000_000:
                self.freq.set(f"{hz/1e6:.6f}")
                self.apply()

    def start(self,demo):
        if self.rx is not None:
            return
        if not self.apply():
            return
        self.error = False
        self.latest = self.render_freq = None
        self.water.clear()
        self.draw()
        self.rx=Receiver(self.value(),demo,self.mode.get())
        self.rx.volume=self.volume
        self.rx.start()
        self.status.set("Запускаю демо…" if demo else "Открываю донгл RTL-SDR…")
        for b in (self.go,self.demo):
            b.configure(state="disabled")
        self.stop_btn.configure(state="normal")

    def stop(self):
        if self.rx:
            self.rx.stop()
            self.stop_btn.configure(state="disabled")

    def send(self,kind,arg):
        if self.rx and not self.rx.stop_event.is_set():
            self.rx.changes.put((kind,arg))

    def set_volume(self,value):
        self.volume=float(value)
        if self.rx:
            self.rx.volume=self.volume

    def record(self):
        if not self.rx:
            self.status.set("Сначала запусти RTL-SDR или демо.")
            return
        try:
            folder=self.app.output_folder()
            folder.mkdir(parents=True,exist_ok=True)
            stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            hz=self.latest[0] if self.latest else self.value().hz
            name=f"IQ_{stamp}_{hz}Hz.wav"
            dest=filedialog.asksaveasfilename(initialdir=folder,initialfile=name,
                                            defaultextension=".wav",filetypes=[("I/Q WAV","*.wav")])
            if dest:
                self.send("record",Path(dest))
        except (OSError,ValueError) as exc:
            self.status.set(f"Папка записи недоступна: {exc}")

    def driver_export(self):
        driver=ROOT/"driver"/"zadig-2.9.exe"
        if not driver.is_file():
            self.status.set("В этой сборке нет встроенного Zadig; смотри инструкцию WinUSB.")
            return
        dest=filedialog.asksaveasfilename(initialfile="zadig-2.9.exe",defaultextension=".exe",
                                        filetypes=[("Zadig","*.exe")])
        if dest:
            try:
                shutil.copyfile(driver,dest)
                self.status.set("Zadig сохранён, не запущен. Сначала сверь VID/PID и Interface 0 по инструкции.")
            except OSError as exc:
                self.status.set(f"Не удалось сохранить Zadig: {exc}")

    def poll(self):
        if self.rx:
            while self.rx:
                try:
                    key,val=self.rx.events.get_nowait()
                except queue.Empty:
                    break
                if key=="stopped":
                    self.rx=None
                    for b in (self.go,self.demo):
                        b.configure(state="normal")
                    self.stop_btn.configure(state="disabled")
                    self.current.set("Приём остановлен · последний спектр")
                    if not self.error:
                        self.status.set("Приём остановлен.")
                elif key=="record":
                    self.rec.set(val)
                else:
                    self.error=key=="error"
                    self.status.set(val)
            if self.rx and self.rx.view is not None and self.rx.view is not self.latest:
                self.latest=self.rx.view
                f,bins,_=self.latest
                if self.render_freq != f:
                    self.water.clear()
                self.water.append(np.interp(np.linspace(0,len(bins)-1,400),np.arange(len(bins)),bins))
                self.draw()
                self.current.set(f"{'ДЕМО' if self.rx.demo else 'RTL-SDR'}   /   {f/1e6:.6f} МГц   /   1.152 MS/s")
                if self.status.get().endswith("Ожидаю отсчёты…"):
                    self.status.set("Принимаю. Клик по спектру настраивает частоту.")
        self.panel.after(80,self.poll)

    def draw(self):
        c=self.canvas
        c.delete("all")
        w,h=c.winfo_width(),c.winfo_height()
        if w<150 or h<110:
            return
        if self.latest is None:
            c.create_text(w//2,h//2,text="Нет спектра. Запусти RTL-SDR или демо.",fill="#a0b3c7")
            return
        freq,data,_=self.latest
        self.render_freq=freq
        l,r,t,b=47,w-15,10,max(58,h//2)
        for level in (0,-25,-50,-75,-100):
            y=t-level*(b-t)/100
            c.create_line(l,y,r,y,fill="#26384a")
            c.create_text(l-4,y,text=str(level),anchor="e",fill="#a0b3c7")
        width=r-l
        a=(np.arange(width)*len(data)//width).astype(int)
        if width <= len(data):
            db=np.maximum.reduceat(data,a)
        else:
            db=data[a]
        coords=np.column_stack((np.arange(l,r),t-np.clip(db,-100,0)*(b-t)/100)).ravel()
        c.create_line(*map(float,coords),fill="#60dfc4")
        for x,offset,anchor in ((l,-SAMPLE_RATE/2,"nw"),((l+r)//2,0,"n"),(r,SAMPLE_RATE/2,"ne")):
            c.create_text(x,b+3,text=f"{(freq+offset)/1e6:.3f}",anchor=anchor,fill="#a0b3c7")
        if self.water and h-b>28:
            raw=np.clip((np.stack(tuple(reversed(self.water)))+90)/70,0,1)
            rgba=np.stack((np.clip(2*raw-0.6,0,1),np.clip(1.5*raw-.15,0,1),
                           np.clip(0.18+2*raw-1.4*raw**2,0,1)),axis=-1)
            img=Image.fromarray((255*rgba).astype(np.uint8)).resize((width,h-b-25))
            self.photo=ImageTk.PhotoImage(img)
            c.create_image(l,b+22,image=self.photo,anchor="nw")
