"""Offline unit tests for Draft Helper automated match data publishing."""
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DH = os.path.dirname(HERE)
REPO = os.path.dirname(DH)
PUBLISH_SCRIPT = os.path.join(REPO, '.github', 'scripts', 'publish_draft_data.py')
sys.path.insert(0, os.path.join(REPO, 'shared'))
sys.path.insert(0, DH)

import advisor        # noqa: E402
import art            # noqa: E402
import phone_export   # noqa: E402
import stove          # noqa: E402


def _png_bytes(width=8, height=8, color=(10, 20, 30)):
    img = np.full((height, width, 3), color, np.uint8)
    ok, buf = cv2.imencode('.png', img)
    assert ok
    return buf.tobytes()


def _git(repo, *args, env=None):
    base_env = {
        **os.environ,
        'GIT_AUTHOR_NAME': 'Test',
        'GIT_AUTHOR_EMAIL': 'test@example.com',
        'GIT_COMMITTER_NAME': 'Test',
        'GIT_COMMITTER_EMAIL': 'test@example.com',
        **(env or {}),
    }
    return subprocess.run(['git', '-C', repo, *args], capture_output=True, text=True, check=True, env=base_env)


def _make_assets_repo(root, files):
    os.makedirs(os.path.join(root, 'assets', 'face'), exist_ok=True)
    for name, data in files.items():
        with open(os.path.join(root, 'assets', 'face', name), 'wb') as f:
            f.write(data)
    _git(root, 'init')
    _git(root, 'add', '.')
    _git(root, 'commit', '-m', 'assets')
    return _git(root, 'rev-parse', 'HEAD').stdout.strip()


def _make_sample_model(data_dir, matches=12000, days=('2026-12-01', '2026-12-29')):
    codes = np.array(['c1001', 'c1002'])
    n = len(codes)
    grades = np.array(['legend', 'emperor'])
    rules = np.array([], dtype='U64')
    arrays = {
        'codes': codes,
        'matches': np.int64(matches),
        'days': np.array(days),
        'grades': grades,
        'rules': rules,
        'pick': np.zeros((10 + 3 * n + len(grades) + len(rules), n), np.float16),
        'preban': np.zeros((2, n), np.float32),
        'ban_hero': np.zeros((n,), np.float32),
        'ban_slot': np.zeros((5,), np.float32),
        'ban_team': np.zeros((n, n), np.float32),
        'ban_other': np.zeros((n, n), np.float32),
        'n_hero': np.array([100, 200], np.int32),
        'n_ally': np.zeros((2, n, n), np.int32),
        'n_enemy': np.zeros((2, n, n), np.int32),
        'n_bannable': np.zeros((n,), np.int32),
        'n_banned': np.zeros((n,), np.int32),
    }
    for prefix in ('v5_', 'v4_'):
        arrays[prefix + 'bias'] = np.float32(0.0)
        arrays[prefix + 'hero'] = np.zeros((n,), np.float32)
        arrays[prefix + 'ally'] = np.zeros((n, n), np.float32)
        arrays[prefix + 'enemy'] = np.zeros((n, n), np.float32)
        for zero_part in ('grade', 'grade_any', 'rule'):
            arrays[prefix + zero_part] = np.zeros((1,), np.float32)
    os.makedirs(data_dir, exist_ok=True)
    model_path = os.path.join(data_dir, 'model.npz')
    gear_path = os.path.join(data_dir, 'gear.json')
    np.savez_compressed(model_path, **arrays)
    with open(gear_path, 'w', encoding='utf-8') as f:
        json.dump({'heroes': {'c1001': {'first': 10, 'n': 20}, 'c1002': {'first': 5, 'n': 15}}}, f)
    return model_path, arrays


def _make_publish_bundle(out_dir, matches, last_day, first_day='2026-12-01', marker=b'a'):
    os.makedirs(out_dir, exist_ok=True)
    info = {
        'format': 1,
        'matches': matches,
        'first_day': first_day,
        'last_day': last_day,
        'model_sha256': hashlib.sha256(marker).hexdigest(),
    }
    files = {
        'heroes.json': b'{"c1001":{"name":"Ras"}}',
        'info.json': json.dumps(info, indent=1).encode('utf-8'),
        'model.bin': marker,
        'pictures.json': b'{"commit":"' + b'0' * 40 + b'","files":[]}',
    }
    packed = phone_export.bundle(files)
    digest = hashlib.sha256(packed).hexdigest()
    zip_name = f'data-{digest[:16]}.zip'
    with open(os.path.join(out_dir, zip_name), 'wb') as f:
        f.write(packed)
    latest = {**info, 'file': zip_name, 'size': len(packed), 'sha256': digest}
    with open(os.path.join(out_dir, 'latest.json'), 'w', encoding='utf-8') as f:
        json.dump(latest, f, indent=1)
    return zip_name, latest


class StorePruneTest(unittest.TestCase):
    def _insert_match(self, store, seq, day, with_build=True):
        row = (seq, f'{day} 12:00:00', 's1', '', 1, 'world_global', 'champion', 2, 'world_asia', 'champion',
               1, 'c1001 c1002 c1003 c1004 c1005', 'c2001 c2002 c2003 c2004 c2005', 'c3001 c3002', 'c3003 c3004',
               'c1001', 'c2001', 10, 120)
        store.db.execute(f'INSERT INTO matches VALUES({",".join("?" * 19)})', row)
        if with_build:
            store.db.execute('INSERT INTO builds VALUES(?,?,?)', (seq, '::', '::'))
        store.db.commit()

    def test_prune_drops_old_matches_and_orphan_builds(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, 'matches.db')
            store = stove.Store(db_path)
            self.assertEqual(store.prune(30), 0)
            self._insert_match(store, 1, '2026-08-01')
            self._insert_match(store, 2, '2026-11-15')
            self._insert_match(store, 3, '2026-12-20')
            self.assertEqual(store.prune(0), 0)
            self.assertEqual(store.count(), 3)
            deleted = store.prune(60)
            self.assertEqual(deleted, 1)
            seqs = [r[0] for r in store.db.execute('SELECT seq FROM matches ORDER BY seq').fetchall()]
            build_seqs = [r[0] for r in store.db.execute('SELECT seq FROM builds ORDER BY seq').fetchall()]
            self.assertEqual(seqs, [2, 3])
            self.assertEqual(build_seqs, [2, 3])
            self.assertEqual(store.db.execute('PRAGMA quick_check').fetchone()[0], 'ok')
            store.db.close()


class UpdateHeroesTest(unittest.TestCase):
    def test_update_heroes_atomic_and_rejects_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            heroes_path = os.path.join(tmp, 'assets', 'heroes.json')
            payload = json.dumps({'en': [
                {'code': 'c1001', 'name': 'Ras', 'attribute_cd': 'fire', 'job_cd': 'knight', 'grade': 3},
                {'code': 'c1002', 'name': 'Cecilia', 'attribute_cd': 'fire', 'job_cd': 'knight', 'grade': 5},
            ]}).encode('utf-8')
            with mock.patch.object(art, 'HEROES', heroes_path), mock.patch.object(art, 'fetch', return_value=payload):
                self.assertEqual(art.update_heroes(log=lambda _: None), 2)
            with open(heroes_path, encoding='utf-8') as f:
                saved = json.load(f)
            self.assertEqual(saved['c1001']['stars'], 3)
            self.assertEqual(saved['c1002']['stars'], 5)
            self.assertFalse(os.path.exists(heroes_path + '.part'))
            with mock.patch.object(art, 'HEROES', heroes_path), mock.patch.object(art, 'fetch', return_value=b'{"en": []}'):
                self.assertRaises(ValueError, art.update_heroes, lambda _: None)


class PublishFromAssetsTest(unittest.TestCase):
    def test_pictures_from_repo_filters_sorts_and_validates(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_dir = os.path.join(tmp, 'assets')
            commit = _make_assets_repo(repo_dir, {
                'c1002_l.png': _png_bytes(color=(1, 2, 3)),
                'c1001_s01_l.png': _png_bytes(color=(4, 5, 6)),
                'c1001_l.png': _png_bytes(color=(7, 8, 9)),
                'c1001_s.png': _png_bytes(color=(10, 11, 12)),
                'c1001_s01_s.png': _png_bytes(color=(13, 14, 15)),
                'readme.txt': b'not a hero picture',
            })
            got = phone_export.pictures_from_repo(repo_dir, min_pictures=4)
            self.assertEqual(got['commit'], commit)
            self.assertEqual([e['name'] for e in got['files']], [
                'c1001_l.png', 'c1001_s01_l.png', 'c1002_l.png', 'c1001_s.png',
            ])
            self.assertRaises(phone_export.ExportError, phone_export.pictures_from_repo, repo_dir, 10)

            bad_repo = os.path.join(tmp, 'bad')
            _make_assets_repo(bad_repo, {'c1001_l.png': b'corrupt'})
            self.assertRaises(phone_export.ExportError, phone_export.pictures_from_repo, bad_repo, 1)

    def test_publish_from_assets_builds_valid_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo_dir = os.path.join(tmp, 'assets')
            commit = _make_assets_repo(repo_dir, {
                'c1001_l.png': _png_bytes(color=(1, 2, 3)),
                'c1002_l.png': _png_bytes(color=(4, 5, 6)),
                'c1001_s.png': _png_bytes(color=(7, 8, 9)),
                'c1002_s.png': _png_bytes(color=(10, 11, 12)),
            })
            data_dir = os.path.join(tmp, 'data')
            model_path, arrays = _make_sample_model(data_dir)
            heroes_path = os.path.join(tmp, 'heroes.json')
            with open(heroes_path, 'w', encoding='utf-8') as f:
                json.dump({'c1001': {'name': 'Ras'}, 'c1002': {'name': 'Cecilia'}}, f)
            out_dir = os.path.join(tmp, 'out')
            with mock.patch.object(advisor, 'MODEL', model_path), mock.patch.object(art, 'HEROES', heroes_path):
                phone_export.publish_from_assets(repo_dir, out_dir, lambda _: None, min_pictures=4)

            with open(os.path.join(out_dir, 'latest.json'), encoding='utf-8') as f:
                latest = json.load(f)
            zip_path = os.path.join(out_dir, latest['file'])
            with open(zip_path, 'rb') as f:
                packed = f.read()
            self.assertEqual(len(packed), latest['size'])
            self.assertEqual(hashlib.sha256(packed).hexdigest(), latest['sha256'])
            with zipfile.ZipFile(io.BytesIO(packed)) as z:
                self.assertEqual(sorted(z.namelist()), ['heroes.json', 'info.json', 'model.bin', 'pictures.json'])
                unpacked = phone_export.unpack_arrays(z.read('model.bin'))
                self.assertTrue(np.array_equal(unpacked['codes'], arrays['codes']))
                self.assertTrue(np.array_equal(unpacked['gear_first'], np.array([10, 5], np.int32)))
                pics = json.loads(z.read('pictures.json'))
                self.assertEqual(pics['commit'], commit)
                self.assertEqual(len(pics['files']), 4)


class PublishScriptTest(unittest.TestCase):
    def _run_script(self, *args):
        return subprocess.run([sys.executable, PUBLISH_SCRIPT, *args], capture_output=True, text=True)

    def _setup_repos(self, tmp):
        remote = os.path.join(tmp, 'remote.git')
        work = os.path.join(tmp, 'work')
        subprocess.run(['git', 'init', '--bare', remote], capture_output=True, check=True)
        subprocess.run(['git', 'clone', remote, work], capture_output=True, check=True)
        with open(os.path.join(work, 'README.md'), 'w', encoding='utf-8') as f:
            f.write('hello\n')
        _git(work, 'add', 'README.md')
        _git(work, 'commit', '-m', 'init')
        _git(work, 'push', 'origin', 'HEAD:refs/heads/main')
        return remote, work

    def test_publish_lifecycle_and_validations(self):
        with tempfile.TemporaryDirectory() as tmp:
            remote, work = self._setup_repos(tmp)
            main_before = _git(work, 'rev-parse', 'HEAD').stdout.strip()
            bundle1 = os.path.join(tmp, 'b1')
            zip1, _ = _make_publish_bundle(bundle1, matches=12000, last_day='2026-12-20', marker=b'one')

            # Dry run does not create branch
            dry = self._run_script('--repo', work, '--data', bundle1)
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertIn('nothing pushed', dry.stdout)
            self.assertEqual(_git(work, 'ls-remote', '--heads', 'origin', 'draft-data').stdout.strip(), '')

            # Initial push creates draft-data without touching main
            push1 = self._run_script('--repo', work, '--data', bundle1, '--push')
            self.assertEqual(push1.returncode, 0, push1.stderr)
            self.assertEqual(_git(work, 'rev-parse', 'HEAD').stdout.strip(), main_before)
            c1 = _git(remote, 'rev-parse', 'refs/heads/draft-data').stdout.strip()
            author = _git(remote, 'show', '-s', '--format=%an <%ae>', c1).stdout.strip()
            self.assertEqual(author, 'maiduchung2004 <267453516+maiduchung2004@users.noreply.github.com>')
            self.assertNotIn('Co-Authored-By', _git(remote, 'show', '-s', '--format=%B', c1).stdout)

            # Same data fails without --allow-unchanged, succeeds with it
            same_fail = self._run_script('--repo', work, '--data', bundle1, '--push')
            self.assertNotEqual(same_fail.returncode, 0)
            same_ok = self._run_script('--repo', work, '--data', bundle1, '--push', '--allow-unchanged')
            self.assertEqual(same_ok.returncode, 0, same_ok.stderr)
            self.assertIn('nothing to publish', same_ok.stdout)

            # Newer data advances parent and keeps previous zip
            bundle2 = os.path.join(tmp, 'b2')
            zip2, _ = _make_publish_bundle(bundle2, matches=12500, last_day='2026-12-21', marker=b'two')
            push2 = self._run_script('--repo', work, '--data', bundle2, '--push')
            self.assertEqual(push2.returncode, 0, push2.stderr)
            c2 = _git(remote, 'rev-parse', 'refs/heads/draft-data').stdout.strip()
            self.assertEqual(_git(remote, 'rev-parse', f'{c2}^').stdout.strip(), c1)
            tree = _git(remote, 'ls-tree', '--name-only', f'{c2}:v1').stdout.splitlines()
            self.assertEqual(sorted(tree), sorted(['latest.json', zip1, zip2]))

            # Too few matches rejected
            small = os.path.join(tmp, 'small')
            _make_publish_bundle(small, matches=500, last_day='2026-12-22', marker=b'three')
            self.assertNotEqual(self._run_script('--repo', work, '--data', small, '--push').returncode, 0)

            # Tampered zip rejected
            bad = os.path.join(tmp, 'bad')
            bad_zip, _ = _make_publish_bundle(bad, matches=15000, last_day='2026-12-23', marker=b'four')
            with open(os.path.join(bad, bad_zip), 'ab') as f:
                f.write(b'x')
            self.assertNotEqual(self._run_script('--repo', work, '--data', bad, '--push').returncode, 0)


if __name__ == '__main__':
    unittest.main()
