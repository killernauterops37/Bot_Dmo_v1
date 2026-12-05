"""Cooperative desktop shutdown, independent of application work."""


class Shutdown:
    def __init__(self, scheduler, alive, finish, status):
        self.scheduler = scheduler
        self.alive = alive
        self.finish = finish
        self.status = status
        self.started = False
        self.done = False

    def start(self):
        if self.started:
            return
        self.started = True
        self.poll()

    def poll(self):
        if self.done:
            return
        if self.alive():
            self.status()
            self.scheduler(100, self.poll)
        else:
            self.done = True
            self.finish()
