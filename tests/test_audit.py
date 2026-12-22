import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from fi_associationid_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Finnish Association Identifier', 'Finland Association Identifier', 'FI Association Identifier', 'fi.associationid', 'Finnish association register number', 'Finland association register number', 'Finnish association ID', 'Finland association ID'):
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate association ID', 'We check association identifier'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```\nvalidate Finnish Association Identifier\n```\n~~~\ncheck FI Association Identifier\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.fi.associationid\nstdnum.fi.associationid.validate(x)', 'import stdnum.fi.associationid as c\nc.is_valid(x)', 'from stdnum.fi import associationid as c\nc.validate(x)', 'from stdnum.fi.associationid import validate as v\nv(x)', 'validate_fi_associationid(x)', 'is_valid_finnish_associationid(x)', 'check_finland_associationid(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('validate_associationid(x)', 'from stdnum.fi.associationid import validate\nvalidate = other\nvalidate(x)', 'from stdnum.fi import associationid as c\nc = other\nc.validate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)
        for module in ('stdnum.fi.alv', 'stdnum.fi.hetu', 'stdnum.fi.ytunnus'):
            for source in (f'import {module}\n{module}.validate(x)', f'import {module} as c\nc.is_valid(x)', f'from {module} import validate as validate_fi_associationid\nvalidate_fi_associationid(x)'):
                self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Finnish Association Identifier.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.fi.associationid import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'fi_associationid_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-fi-associationid-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Finnish Association Identifier.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.fi.associationid import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-fi-associationid-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check Finnish Association Identifier.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'fi_associationid_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        for args in (['audit', str(ROOT)], [str(ROOT)]):
            result = subprocess.run([sys.executable, '-m', 'fi_associationid_validation_claim_audit'] + args, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        import pkgutil
        import stdnum.fi
        from stdnum.fi import associationid
        self.assertEqual({m.name for m in pkgutil.iter_modules(stdnum.fi.__path__)}, {'alv', 'associationid', 'hetu', 'veronumero', 'ytunnus'})
        for name in ('compact', 'validate', 'is_valid', 'format'):
            self.assertTrue(callable(getattr(associationid, name)))
        for name in ('checksum', 'calc_check_digit', 'calc_check_digits', 'info', 'split', 'mask', 'get_type'):
            self.assertFalse(hasattr(associationid, name))

    def test_values(self):
        from stdnum.fi import associationid
        for value, expected in (('123.123', '123123'), ('12.123', '12123'), ('1.123', '1123'), ('123', '123'), ('1', '1'), ('6', '6'), ('01', '01'), ('92', '92'), ('100', '100'), ('000', '000'), ('000000', '000000'), ('123456', '123456'), ('123-123', '123123'), ('123_123', '123123'), ('123+123', '123123'), ('123 123', '123123'), ('1.2.3', '123'), ('  123  ', '123'), ('１２３', '123')):
            with self.subTest(value=value):
                self.assertEqual(associationid.compact(value), expected)
                self.assertEqual(associationid.validate(value), expected)
                self.assertTrue(associationid.is_valid(value))
        self.assertEqual(associationid.compact('123/123'), '123/123')
        for value, expected in (('123', '123'), ('1234', '1.234'), ('123456', '123.456'), ('1234567', '1234.567'), ('', '')):
            self.assertEqual(associationid.format(value), expected)

    def test_errors(self):
        from stdnum.fi import associationid
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidComponent
        for error, values in ((InvalidFormat, ('', '12df', '123/123', '...', '-', '+')), (InvalidLength, ('1234567',)), (InvalidComponent, ('2', '0', '00', '93', '99'))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        associationid.validate(value)
                    self.assertFalse(associationid.is_valid(value))
