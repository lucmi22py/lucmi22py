import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build
from transfer import transfer


class TokenTest(unittest.TestCase):
    @patch.dict(os.environ, PROFILE_TOKEN='profile', GITHUB_TOKEN='public')
    @patch('urllib.request.urlopen')
    def test_language_requests(self, opener):
        repos = [dict(name=name, private=private, fork=False, stargazers_count=0)
                 for name, private in [('one', False), ('two', True)]]
        responses = [{'login': build.USER}, repos, {'Python': 1}, {'Python': 2}]
        opener.return_value.__enter__.return_value.read.side_effect = [
            json.dumps(r).encode() for r in responses]
        self.assertEqual(build.Data({}).languages(True)['bytes'], {'Python': 3})
        requests = [call.args[0] for call in opener.call_args_list]
        self.assertEqual([r.get_header('Authorization') for r in requests],
                         ['Bearer profile', 'Bearer profile', 'Bearer public', 'Bearer profile'])
        for request in requests:
            self.assertNotIn('Authorization', request.headers)


class ArtifactTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / 'artifact'
        self.target = Path(tmp.name) / 'target'
        transfer(Path(__file__).resolve().parents[1], self.source, publish=False)
        self.image = next((self.source / 'assets/gen').iterdir())

    def test_round_trip(self):
        transfer(self.source, self.target, publish=True)
        for path in self.source.rglob('*'):
            if path.is_file():
                self.assertEqual(path.read_bytes(), (self.target / path.relative_to(self.source)).read_bytes())

    def test_invalid_artifacts(self):
        for kind in ('extra', 'missing', 'symlink', 'oversize', 'wrong_root'):
            with self.subTest(kind=kind):
                original = self.image.read_bytes()
                extra = self.source / 'unexpected'
                self.image.unlink()
                if kind == 'extra':
                    self.image.write_bytes(original)
                    extra.touch()
                elif kind == 'symlink':
                    self.image.symlink_to(self.source / 'README.md')
                elif kind == 'oversize':
                    self.image.write_bytes(original + b' ' * 80_001)
                elif kind == 'wrong_root':
                    self.image.write_text('<svg xmlns="invalid"/>')
                with self.assertRaises(ValueError):
                    transfer(self.source, self.target, publish=True)
                self.assertFalse(self.target.exists())
                extra.unlink(missing_ok=True)
                self.image.unlink(missing_ok=True)
                self.image.write_bytes(original)
