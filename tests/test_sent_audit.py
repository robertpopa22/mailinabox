import datetime as dt
import gzip
import importlib.util
import json
from pathlib import Path

import pytest

ZONE = Path(__file__).resolve().parents[1] / 'setup/geseidl_edition/zones/mail'
SPEC = importlib.util.spec_from_file_location('sent_audit', ZONE / 'sent_audit.py')
a = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(a)

@pytest.fixture(autouse=True)
def temporary_files_only(monkeypatch):
    # Windows lacks this Linux flag. Test rotation with ordinary files in tmp_path.
    if a.os.name == 'nt':
        monkeypatch.setattr(a.os, 'O_NOFOLLOW', a.os.O_BINARY, raising=False)


@pytest.mark.parametrize('version', ['2.3.21', '2.4.5-2+ubuntu24.04'])
def test_variants(version):
    config = ('  mailbox INBOX.Sent {\n    special_use = \\Sent\n  }\n'
              '  mailbox "Sent Messages" {\n    special_use = "\\\\Sent"\n  }\n')
    roles = a.destinations(config)
    assert roles == {'INBOX.Sent', 'Sent Messages'}
    text = a.render(version, roles)
    assert 'metric miab_old_sent {' in text
    assert 'metric miab_old_messages {' not in text
    assert 'metric miab_old_inbox_sent {' not in text
    assert text.count('127.0.0.1:19782/v1/') == len(a.ALIASES) - 2
    assert all(line.strip().split()[2:] == list(a.FIELDS)
               for line in text.splitlines() if line.strip().startswith('fields ='))
    assert 'cmd_args' not in text and 'cmd_name="SEARCH"' not in text


def test_minimal_fields():
    event = {'end_time': dt.datetime.now(dt.timezone.utc).isoformat(),
             'fields': dict(user='mail@example.invalid', remote_ip='192.0.2.1', remote_port=50000,
                            cmd_name='STATUS', tagged_reply_state='NO')}
    assert a.normalize('items', event)['candidate'] == 'Sent Items'
    with pytest.raises(ValueError):
        a.normalize('unknown', event)
    for key in ['cmd_args', 'cmd_human_args', 'tagged_reply', 'session', 'subject']:
        with pytest.raises(ValueError):
            a.normalize('items', {**event, 'fields': {**event['fields'], key: 'secret'}})
    with pytest.raises(ValueError):
        a.destinations('')


def test_rotation(tmp_path):
    today = dt.datetime.now(dt.timezone.utc).date()
    def f(days):
        return tmp_path / ((today - dt.timedelta(days=days)).isoformat() + '.jsonl')
    for days in (1, 29, 30):
        f(days).write_bytes(b'{"synthetic":true}\n')
    j = a.Journal(tmp_path)
    j.write({'current': True})
    for days in (1, 29):
        assert not f(days).exists()
        with gzip.open(str(f(days)) + '.gz') as old:
            assert old.read() == b'{"synthetic":true}\n'
    assert not f(30).exists()
    assert json.loads(f(0).read_bytes()) == {'current': True}
    j.rotate(today + dt.timedelta(days=1))
    assert not Path(str(f(29)) + '.gz').exists()
    assert len(list(tmp_path.iterdir())) == 2


def test_quota(tmp_path, monkeypatch):
    monkeypatch.setattr(a, 'DAY_LIMIT', 16)
    j = a.Journal(tmp_path)
    j.write({'ok': 1})
    j.write({'large': 'x' * 24})
    assert j.full and json.loads(next(tmp_path.iterdir()).read_bytes()) == {'ok': 1}
