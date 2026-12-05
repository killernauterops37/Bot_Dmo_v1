import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import panel_local


class LocalPreferencesTests(unittest.TestCase):
    def test_profile_roundtrip_and_safe_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(panel_local, 'PROFILES', root / 'perfiles'), patch.object(panel_local, 'LEGACY_PROFILES', root / 'old.json'):
                panel_local.write_json(root / 'old.json', {'Anterior': {'example': 1}})
                panel_local.save_profile('../Perfil nuevo', {'example': 2})
                self.assertEqual(panel_local.profile_path('../Perfil nuevo').parent, root / 'perfiles')
                self.assertEqual(panel_local.load_profiles(), {'Anterior': {'example': 1}, '../Perfil nuevo': {'example': 2}})
                panel_local.save_profile('../Perfil nuevo', {'example': 3})
                self.assertEqual(panel_local.load_profiles()['../Perfil nuevo'], {'example': 3})

    def test_window_restores_on_secondary(self):
        areas = [(0, 0, 1920, 1032), (-1920, 0, 0, 1032)]
        self.assertEqual(panel_local.visible_rect((-1500, 100, 400, 600), areas), (-1500, 100, 400, 600))

    def test_disconnected_monitor(self):
        self.assertEqual(panel_local.visible_rect((-1500, 100, 400, 600), [(0, 0, 1920, 1032)]), (0, 100, 400, 600))

    def test_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bad.json'
            path.write_text('{broken', encoding='utf-8')
            self.assertEqual(panel_local.read_json(path, {}), {})


if __name__ == '__main__':
    unittest.main()
