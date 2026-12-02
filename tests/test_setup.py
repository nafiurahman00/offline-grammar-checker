import contextlib
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from offline_grammar_checker import setup


class SetupTests(unittest.TestCase):
    def test_bad_archive_is_removed_so_the_next_run_downloads_again(self):
        good = io.BytesIO()
        with ZipFile(good, 'w') as archive:
            archive.writestr('LanguageTool-6.6/languagetool-server.jar', '')
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / 'LanguageTool-6.6'
            cached = Path(directory) / 'LanguageTool-6.6.zip'
            cached.write_bytes(b'interrupted download')
            with patch.object(setup, 'DEFAULT_HOME', home), \
                    patch.object(setup, 'SHA256', hashlib.sha256(good.getvalue()).hexdigest()), \
                    patch.object(setup.shutil, 'which', return_value='java'), \
                    patch.object(setup, 'urlopen') as urlopen, contextlib.redirect_stdout(io.StringIO()):
                urlopen.return_value.__enter__.return_value = io.BytesIO(good.getvalue())
                with self.assertRaisesRegex(SystemExit, 'checksum'):
                    setup.main()
                self.assertFalse(cached.exists())
                urlopen.assert_not_called()
                setup.main()
                self.assertTrue((home / 'languagetool-server.jar').is_file())


if __name__ == '__main__':
    unittest.main()
