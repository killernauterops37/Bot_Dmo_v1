import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import panel_local


class ValidationTests(unittest.TestCase):
    def config(self):
        return {'skills': [], 'pociones': [], 'nombres': [], 'telegram': False}

    def test_valid(self):
        self.assertEqual(panel_local.validate_config(self.config()), self.config())

    def test_invalid_fields(self):
        for key, value in [('skills', [None]), ('nombres', [42]), ('telegram', 'false'), ('pociones', [{'tecla':'x','condicion':'cada','valor':'NaN'}])]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                panel_local.validate_config(dict(self.config(), **{key:value}))

    def test_backup_and_session_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with patch.object(panel_local,'PROFILES',root/'profiles'), patch.object(panel_local,'SESSIONS',root/'sessions.json'):
                panel_local.save_profile('Test', {'value':1})
                panel_local.save_profile('Test', {'value':2})
                self.assertEqual(panel_local.read_json(panel_local.profile_path('Test').with_suffix('.json.bak'), {})['config'], {'value':1})
                panel_local.save_session('2026-01-01T00:00:00', 65)
                panel_local.save_session('2026-01-01T01:00:00', 35)
                self.assertEqual(panel_local.session_summary(), (2,100))
