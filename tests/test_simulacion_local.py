import unittest
from simulacion_local import Simulation


class SimulationTests(unittest.TestCase):
    def test_pause_and_resume(self):
        s=Simulation(); s.start(); s.tick(); s.pause(); s.tick()
        self.assertEqual(s.elapsed,1)
        s.resume(); s.tick(); s.tick(); self.assertEqual(s.events,1)

    def test_error_stops_time_and_reset(self):
        s=Simulation(); s.start(); s.tick(); s.fail(); s.tick(); s.resume()
        self.assertEqual((s.state,s.elapsed),('Error',1))
        s.stop(); s.start(); self.assertEqual((s.state,s.elapsed,s.events),('Activo',0,0))

    def test_idle(self):
        s=Simulation(); s.tick(); s.resume(); self.assertEqual((s.state,s.elapsed),('Detenido',0))
