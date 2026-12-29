"""Cross-version regression using two real embedded APK runtimes, on a fresh temp directory only.

Call with the pinned 0.3.4 build then the candidate. No source-tree imports, network,
device access, user-supplied data directory, mock saves or live credentials.
"""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def phase(name, root, runtime):
    def offline(event, args):
        if event in ('socket.connect', 'socket.getaddrinfo', 'socket.sendto'):
            raise AssertionError('Migration must be offline')
    sys.addaudithook(offline)
    sys.path.insert(0, str(runtime))
    import mobile
    from lite import LiteWorld
    assert Path(mobile.__file__).parent == runtime

    def q(op, **kw):
        return mobile.handle(dict(root=str(root), op=op, online=False, **kw))

    def new(enabled):
        config = dict(family='东方仙侠' if enabled else '都市日常',
                      subgenre='宗门收徒' if enabled else '校园恋爱',
                      title='旧山门' if enabled else '开学日', system=enabled,
                      character={'name': '顾南'}, seed=42)
        p = q('preview', config=config, source='旧版离线验收')
        return q('create', mode='ultra', token=p['token'])['id']

    def summary(wid):
        read = q('read', id=wid)
        events = json.loads(q('backup_export', id=wid)['content'])['events']
        with closing(LiteWorld(root / (wid + '.sqlite'), offline=True)) as w:
            state = w.kernel.state()
            w.kernel.verify()
        assert events and read['revision'] == len(events)
        return dict(state=digest(state), rows=[e['hash'] for e in events],
                    ledger=digest(events), title=read['title'], time=read['worldtime'],
                    revision=read['revision'], history=digest(q('history', id=wid)['lines']))

    def has_one_receipt(wid):
        data = q('read', id=wid)
        cards = data['system_cards']
        assert not next(c for c in cards['cards'] if c['id'] == 'starter')['available']
        receipts = [e for e in cards['events'] if e['kind'] == 'receipt']
        assert len(receipts) == 1
        assert receipts[0]['delta'] == {'food': 2, 'herbs': 2, 'tw_merit': 2, 'water': 2}

    def replay_claim(wid, initial):
        return q('system', id=wid, revision=initial, operation='claim', request='rc-upgrade-starter', item='starter')

    record = root.parent / 'assertions.json'
    if name == 'old':
        assert not q('shelf')['worlds']
        a, b = new(True), new(False)
        initial = q('read', id=a)['revision']
        replay_claim(a, initial)
        for wid in (a, b):
            q('act', id=wid, revision=q('read', id=wid)['revision'], intent='等待')
            assert q('history', id=wid)['lines']
        has_one_receipt(a)
        assert q('episode_settings')['perspective'] == '第三人称限知'
        q('world_rename', id=b, title='更名后归档')
        q('set_episode_settings', settings={'length': '长', 'pace': '慢节奏'})
        expected = dict(a=a, b=b, original=[summary(a), summary(b)], initial=initial)
        q('world_archive', id=b, confirmed=True)
        record.write_text(json.dumps(expected))
    else:
        data = json.loads(record.read_text())
        a, b = data['a'], data['b']
        old_a, old_b = data['original']
        shelf = q('shelf')
        episode = q('episode_settings')
        assert (episode['length'], episode['pace'], episode['perspective']) == ('长', '慢节奏', '第三人称限知')
        has_one_receipt(a)
        if name == 'upgrade':
            assert [w['id'] for w in shelf['archived_worlds']] == [b]
            assert [w['id'] for w in shelf['worlds']] == [a]
            assert summary(a) == old_a
            q('world_restore', id=b)
            assert summary(b) == old_b
            plain = q('read', id=b)
            assert plain['panel']['system_enabled'] is False
            assert not plain['system_cards']['cards'] and not plain['system_cards']['events']
            assert q('read', id=a)['panel']['system_enabled'] is True
            for wid in (a, b):
                assert not any(p['id'] == 'needs' for p in q('read', id=wid)['panel']['panels'])
            replay_claim(a, data['initial'])
            assert summary(a) == old_a
            has_one_receipt(a)
            args = dict(id=a, revision=old_a['revision'])
            proposal = q('advisor_setting_preview', **args, proposal={'kind': 'setting', 'text': '地理：城北有一片旧街'})
            assert not q('advisor_status', id=a)['author_context']['setting']
            token = proposal['receipt']['token']
            for _ in range(2):
                assert not q('advisor_setting_adopt', **args, confirmed=True, token=token)['action_executed']
            assert q('advisor_status', id=a)['author_context']['setting'] == ['地理：城北有一片旧街']
            assert not q('advisor_status', id=b)['author_context']['setting']
            assert summary(a) == old_a
            q('advisor_setting_revert', **args, confirmed=True, token=token)
            assert not q('advisor_status', id=a)['author_context']['setting']
            assert summary(a) == old_a
            continued = q('act', **args, intent='等待')
            assert continued['revision'] > old_a['revision']
            data['continued'] = summary(a)
            assert data['continued']['rows'][:len(old_a['rows'])] == old_a['rows']
            assert digest(q('history', id=a, end=old_a['revision'])['lines']) == old_a['history']
            record.write_text(json.dumps(data))
        else:
            assert name == 'restart'
            assert summary(b) == old_b
            assert sorted(w['id'] for w in shelf['worlds']) == sorted([a, b])
            assert not shelf['archived_worlds'] and not q('advisor_status', id=a)['author_context']['setting']
            assert summary(a) == data['continued']
            replay_claim(a, data['initial'])
            assert summary(a) == data['continued']
            has_one_receipt(a)
            assert not q('advisor_history', id=a)['messages']
    assert q('usage')['calls'] == 0
    mobile.WORLD_POOL.close()
    print(f'PASS {name}: 2 synthetic SQLite worlds, usage=0', flush=True)


def run_apks(old, new):
    with tempfile.TemporaryDirectory(prefix='tw-v034-') as t:
        root = Path(t) / 'worlds'
        root.mkdir()
        packages = {}
        for name, apk in [('old', old), ('upgrade', new)]:
            runtime = Path(t) / name
            with ZipFile(apk) as z:
                payload = z.read('assets/game.zip')
            packages[name] = sha256(payload).hexdigest()
            with ZipFile(BytesIO(payload)) as game:
                assert game.testzip() is None
                game.extractall(runtime)
        assert packages['old'] != packages['upgrade']
        for name in ('old', 'upgrade', 'restart'):
            target = 'old' if name == 'old' else 'upgrade'
            command = ('import runpy,sys;from pathlib import Path;'
                       'runpy.run_path(sys.argv[1])["phase"](sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]))')
            subprocess.run([sys.executable, '-I', '-B', '-c', command, str(Path(__file__).resolve()),
                            name, str(root), str(Path(t) / target)], check=True)
        print('PASS 0.3.4 → V2 hosted APK runtime migration: exact event ledger, replay state, '
              'history, clock, archived shelf, prefs, claim idempotency, author isolation and continued play. '
              'PackageManager installation is tested separately.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('This test requires assertions.')
    if len(sys.argv) == 3:
        run_apks(*sys.argv[1:])
    else:
        raise SystemExit('Expected 0.3.4 and V2 APK paths')
