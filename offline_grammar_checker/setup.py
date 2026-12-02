"""Explicit, one-time installation of the optional local grammar engine.

Run: python -m offline_grammar_checker.setup
No editor startup or check ever downloads this engine automatically.
"""

import hashlib
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from .languagetool import DEFAULT_HOME

URL = 'https://languagetool.org/download/LanguageTool-6.6.zip'
SHA256 = '53600506b399bb5ffe1e4c8dec794fd378212f14aaf38ccef9b6f89314d11631'


def main():
    if shutil.which('java') is None:
        raise SystemExit('Install Java first, then run this setup again.')
    cache = DEFAULT_HOME.parent
    cache.mkdir(parents=True, exist_ok=True)
    archive_path = cache / 'LanguageTool-6.6.zip'
    if not archive_path.exists():
        print('Downloading the optional LanguageTool engine from languagetool.org (~240 MiB)…', flush=True)
        partial = archive_path.with_suffix('.zip.part')
        try:
            with urlopen(URL, timeout=60) as response, partial.open('wb') as output:
                shutil.copyfileobj(response, output)
            partial.replace(archive_path)
        finally:
            partial.unlink(missing_ok=True)
    digest = hashlib.sha256()
    with archive_path.open('rb') as downloaded:
        for block in iter(lambda: downloaded.read(1024 * 1024), b''):
            digest.update(block)
    if digest.hexdigest() != SHA256:
        # A kept archive would fail every later run, even after a good download.
        archive_path.unlink()
        raise SystemExit('LanguageTool archive checksum differs from the pinned distribution; refusing installation. '
                         'The archive was removed, so running this setup again downloads it afresh.')
    if not (DEFAULT_HOME / 'languagetool-server.jar').is_file():
        with tempfile.TemporaryDirectory(dir=cache) as temporary:
            target = Path(temporary)
            with ZipFile(archive_path) as archive:
                for entry in archive.infolist():
                    if not (target / entry.filename).resolve().is_relative_to(target):
                        raise SystemExit('Unsafe path in the LanguageTool archive.')
                archive.extractall(target)
            shutil.move(str(target / DEFAULT_HOME.name), str(DEFAULT_HOME))
    print(f'Local LanguageTool is ready at {DEFAULT_HOME}. Restart the grammar-enabled editor to use it.')


if __name__ == '__main__':
    main()
