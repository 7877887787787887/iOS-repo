"""Reject malformed trial archives without extracting or touching a device."""
from pathlib import Path
import runpy
import stat
import tempfile
import warnings
import zipfile

module = runpy.run_path(str(Path(__file__).with_name('export-h4-yuv.py')))
specs = module['inventory']()
prefix = module['PREFIX']
first, (length, _) = next(iter(specs.items()))


with tempfile.TemporaryDirectory() as temporary:
    path = Path(temporary) / 'bad.zip'
    for case in ('missing', 'duplicate', 'symlink', 'size', 'content'):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            with zipfile.ZipFile(path, 'w') as archive:
                for name, (size, _) in specs.items():
                    if case == 'missing' and name == first:
                        continue
                    info = zipfile.ZipInfo(prefix + name)
                    info.external_attr = (stat.S_IFREG | 0o400) << 16
                    body = bytes(size if name == first else 0)
                    if name == first:
                        if case == 'symlink':
                            info.external_attr = (stat.S_IFLNK | 0o777) << 16
                        if case == 'size':
                            body += b'x'
                    archive.writestr(info, body)
                if case == 'duplicate':
                    archive.writestr(prefix + first, b'')
        try:
            module['verify'](path)
        except ValueError as error:
            expected = ('inventory' if case in ('missing', 'duplicate') else
                        'type or size' if case in ('symlink', 'size') else 'checksum')
            if expected not in str(error):
                raise
        else:
            raise AssertionError('Accepted ' + case)
        print('PASS rejected', case)
print('LIMIT malformed archive checks only. No boot or hardware test.')
