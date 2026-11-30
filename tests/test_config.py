import os
import tempfile
import unittest
from unittest.mock import patch
from tablebuddy.config import config_path, load_settings, save_settings, DEFAULTS

class ConfigTest(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'XDG_CONFIG_HOME':d}):
            self.assertEqual(load_settings(), DEFAULTS)
            s = {'base':'http://localhost:28765/v1','key':'secret','model':'日本語','port':9000,'ca_file':'/tmp/ca.pem'}
            self.assertEqual(save_settings(s), s)
            self.assertEqual(load_settings(), s)
            if os.name != 'nt': self.assertEqual(config_path().stat().st_mode & 0o777, 0o600)
            with self.assertRaises(ValueError): save_settings({**s,'port':0})
            self.assertEqual(load_settings(), s)
            save_settings({**s,'key':''})
            self.assertEqual(load_settings()['key'],'')
    def test_migrate_old_config(self):
        import json
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'XDG_CONFIG_HOME':d}):
            old = config_path().parent.parent / 'datachat' / 'config.json'
            old.parent.mkdir()
            old.write_text(json.dumps({'key':'secret','port':9001,'model':'old'}))
            self.assertEqual(load_settings()['model'], 'old')
            self.assertTrue(config_path().exists())
            self.assertTrue(old.exists())
            save_settings({'model':'new'})
            self.assertEqual(load_settings()['model'], 'new')
            if os.name != 'nt': self.assertEqual(config_path().stat().st_mode & 0o777, 0o600)
    def test_corrupt(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'XDG_CONFIG_HOME':d}):
            p=config_path(); p.parent.mkdir(); p.write_text('{')
            with self.assertRaises(ValueError): load_settings()

if __name__ == '__main__': unittest.main()
