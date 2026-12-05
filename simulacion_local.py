"""Offline UI state simulator; no game, network, or input automation imports."""
import tkinter as tk
from tkinter import ttk


class Simulation:
    def __init__(self):
        self.state = 'Detenido'
        self.elapsed = 0
        self.events = 0

    def start(self):
        if self.state == 'Detenido':
            self.elapsed = self.events = 0
            self.state = 'Activo'

    def pause(self):
        if self.state == 'Activo': self.state = 'Pausado'

    def resume(self):
        if self.state == 'Pausado': self.state = 'Activo'

    def stop(self): self.state = 'Detenido'

    def fail(self):
        if self.state == 'Activo': self.state = 'Error'

    def tick(self):
        if self.state == 'Activo':
            self.elapsed += 1
            if self.elapsed % 3 == 0: self.events += 1


class SimulationWindow:
    def __init__(self, parent):
        self.model = Simulation()
        self.window = tk.Toplevel(parent)
        self.window.title('Simulacion local - sin juego')
        self.window.transient(parent)
        self.window.grab_set()
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        self.timer = None
        frame = ttk.Frame(self.window, padding=12); frame.pack(fill='both', expand=True)
        ttk.Label(frame,text='PRUEBA LOCAL | No envia teclas, clics ni mensajes').pack(anchor='w')
        self.status=tk.StringVar(master=self.window)
        ttk.Label(frame,textvariable=self.status).pack(anchor='w', pady=8)
        buttons=ttk.Frame(frame); buttons.pack(fill='x')
        self.buttons={}
        for label, method in [('Iniciar','start'),('Pausar','pause'),('Continuar','resume'),('Detener','stop'),('Simular error','fail')]:
            button=ttk.Button(buttons,text=label,command=lambda m=method:self.action(m)); button.pack(side='left',padx=2); self.buttons[method]=button
        self.log=tk.Text(frame,height=10,width=65,state='disabled',wrap='word'); self.log.pack(fill='both',expand=True,pady=8)
        ttk.Button(frame,text='Cerrar simulacion',command=self.close).pack(anchor='e')
        self.render(); self.schedule()

    def action(self, method):
        previous=self.model.state
        getattr(self.model,method)()
        if self.model.state != previous: self.add_log(previous+' -> '+self.model.state)
        self.render()

    def add_log(self, text):
        self.log.configure(state='normal'); self.log.insert('end',text+'\n')
        if int(self.log.index('end-1c').split('.')[0])>200: self.log.delete('1.0','2.0')
        self.log.see('end'); self.log.configure(state='disabled')

    def render(self):
        state=self.model.state
        self.status.set(f'Estado: {state} | Tiempo simulado: {self.model.elapsed} s | Eventos: {self.model.events}')
        allowed={'start':state=='Detenido','pause':state=='Activo','resume':state=='Pausado','stop':state!='Detenido','fail':state=='Activo'}
        for method, button in self.buttons.items(): button.configure(state='normal' if allowed[method] else 'disabled')

    def schedule(self): self.timer=self.window.after(1000,self.tick)

    def tick(self):
        before=self.model.events; self.model.tick()
        if self.model.events!=before: self.add_log('Evento de prueba generado')
        self.render(); self.schedule()

    def close(self):
        if self.timer is not None: self.window.after_cancel(self.timer)
        self.window.grab_release(); self.window.destroy()
