import unittest
from cierre_panel import Shutdown


class ShutdownTests(unittest.TestCase):
    def test_idle_closes_once(self):
        events=[]
        close=Shutdown(lambda *args: events.append('scheduled'), lambda:False, lambda:events.append('closed'), lambda:events.append('waiting'))
        close.start(); close.start(); close.poll()
        self.assertEqual(events,['closed'])

    def test_waits_without_blocking(self):
        pending=[]; events=[]; running=[True]
        close=Shutdown(lambda ms,callback: pending.append(callback), lambda:running[0], lambda:events.append('closed'), lambda:events.append('waiting'))
        close.start(); close.start()
        self.assertEqual(len(pending),1)
        pending.pop()(); self.assertEqual(events,['waiting','waiting'])
        running[0]=False; pending.pop()()
        self.assertEqual(events,['waiting','waiting','closed'])
