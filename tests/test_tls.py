import ssl
import unittest
from unittest.mock import patch, Mock
from tablebuddy.tls import create_ssl_context
from tablebuddy.config import validate_settings

class TLSTest(unittest.TestCase):
    def test_default(self):
        ctx = create_ssl_context()
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)
    def test_extra_ca(self):
        ctx = Mock()
        with patch('tablebuddy.tls.ssl.create_default_context', return_value=ctx):
            self.assertIs(create_ssl_context('/tmp/ca.pem'), ctx)
            ctx.load_verify_locations.assert_called_once_with(cafile='/tmp/ca.pem')
    def test_invalid_ca(self):
        with self.assertRaises(OSError):
            create_ssl_context('/nonexistent/tablebuddy-ca.pem')
    def test_legacy_config(self):
        self.assertEqual(validate_settings({'model':'local'})['ca_file'], '')
