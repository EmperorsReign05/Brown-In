from pathlib import Path
import verification


def test_fingerprint_normalizes_windows_and_posix_newlines(tmp_path, monkeypatch):
    monkeypatch.setattr(verification,'ROOT',tmp_path)
    for name in ('requirements.txt','web/package.json','web/package-lock.json','web/tsconfig.json',
                 'web/src/reviewer-evidence.json','Makefile','docs/limits.md'):
        path=tmp_path/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(b'first\nsecond\n')
    source=tmp_path/'api'/'example.py'
    source.parent.mkdir(parents=True,exist_ok=True)
    source.write_bytes(b'alpha\nbeta\n')
    original=verification.source_fingerprint()
    source.write_bytes(b'alpha\r\nbeta\r\n')
    assert verification.source_fingerprint()==original
    snapshot = tmp_path / 'web/src/reviewer-evidence.json'
    snapshot.write_bytes(b'changed\n')
    assert verification.source_fingerprint() != original
    snapshot.write_bytes(b'first\nsecond\n')
    source.write_bytes(b'alpha\r\nchanged\r\n')
    assert verification.source_fingerprint()!=original
