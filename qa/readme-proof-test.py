"""Test release qualification proof presentation; no compiler or package build required."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('proof', SOURCE / 'qa/readme-proof.py')
proof = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(proof)


class ProofTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.version = proof.read_json(SOURCE / 'kit/DEPENDENCIES.json')['kit']
        self.receipt = 'qa/release-qualification-rc' + self.version.rsplit('.', 1)[1] + '.json'
        for name in ('README.md', 'RELEASE-QUALIFICATION.md', 'kit/DEPENDENCIES.json', 'kit/compiler/bundle/SHA256SUMS', self.receipt):
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((SOURCE / name).read_bytes())
        self.path = self.root / self.receipt
        self.original = proof.read_json(self.path)

    def test_real_receipt_and_idempotence(self):
        proof.update(self.root, True)
        before = (self.root / 'RELEASE-QUALIFICATION.md').read_bytes()
        proof.update(self.root, False)
        self.assertEqual(before, (self.root / 'RELEASE-QUALIFICATION.md').read_bytes())
        self.assertIn(f']({self.receipt})', proof.section(self.root))

    def test_product_readme_is_not_modified(self):
        path = self.root / 'README.md'
        before = path.read_bytes()
        self.assertNotIn(proof.START.encode(), before)
        proof.update(self.root, False)
        proof.update(self.root, True)
        self.assertEqual(before, path.read_bytes())

    def test_stale_link_and_historical_preservation(self):
        path = self.root / 'RELEASE-QUALIFICATION.md'
        before = path.read_text()
        stale = before.replace(f']({self.receipt})', '](qa/release-qualification-rc1.json)', 1)
        path.write_text(stale)
        with self.assertRaisesRegex(ValueError, 'stale'):
            proof.update(self.root, True)
        self.assertEqual(stale, path.read_text())
        proof.update(self.root, False)
        self.assertEqual(before, path.read_text())

    def test_missing_receipt(self):
        self.path.unlink()
        with self.assertRaises(FileNotFoundError):
            proof.update(self.root, False)

    def test_manifest_drift(self):
        with (self.root / 'kit/compiler/bundle/SHA256SUMS').open('ab') as stream:
            stream.write(b'\n')
        with self.assertRaisesRegex(ValueError, 'manifest mismatch'):
            proof.update(self.root, False)

    def test_bad_receipts(self):
        def modify(path, value):
            obj = copy.deepcopy(self.original)
            leaf = obj
            for key in path[:-1]:
                leaf = leaf[key]
            leaf[path[-1]] = value
            return obj
        fixtures = [
            (modify(['schema'], 2), 'schema'),
            (modify(['cohorts', 0, 'identity', 'kit'], '1.22.0-rc.1'), 'identity'),
            (modify(['cohorts', 0, 'identity', 'source_sha256'], '0' * 64), 'identity'),
            (modify(['cohorts', 0, 'support', 'matrix'], 'fail'), 'support'),
            (modify(['cohorts', 0, 'checks', 'native_doctor'], 'fail'), 'check'),
            (modify(['cohorts', 0, 'frontend'], 'other'), 'frontend'),
            (modify(['cohorts', 0, 'python'], '3.13.5](https://example.com)'), 'version'),
            (modify(['cohorts'], self.original['cohorts'][:-1]), 'incomplete'),
            (modify(['cohorts'], self.original['cohorts'] + self.original['cohorts'][:1]), 'duplicate'),
            (modify(['cohorts', 0, 'checks'], {'native_doctor':'pass', 'installed_inventory_after_use':'pass'}), 'inconsistent'),
        ]
        before = (self.root / 'RELEASE-QUALIFICATION.md').read_bytes()
        for receipt, error in fixtures:
            with self.subTest(error=error):
                self.path.write_text(json.dumps(receipt))
                with self.assertRaisesRegex(ValueError, error):
                    proof.update(self.root, False)
                self.assertEqual(before, (self.root / 'RELEASE-QUALIFICATION.md').read_bytes())

    def test_duplicate_json(self):
        self.path.write_text('{"schema":1,"schema":1}')
        with self.assertRaisesRegex(ValueError, 'duplicate JSON'):
            proof.update(self.root, True)

    def test_duplicate_marker(self):
        path = self.root / 'RELEASE-QUALIFICATION.md'
        path.write_text(path.read_text() + proof.START)
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            proof.update(self.root, False)


if __name__ == '__main__':
    unittest.main(verbosity=2)
