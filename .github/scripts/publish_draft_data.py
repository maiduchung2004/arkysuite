"""Publish Draft Helper's match data to the `draft-data` branch (used by GitHub Actions).
  python .github/scripts/publish_draft_data.py [--push] [--allow-unchanged] [--repo FOLDER] [--data FOLDER]
Without --push: fetch the branch and show what would change. The commit is made without touching the
working tree, the index or a local branch, and the push is never forced. The zip before the newest
one stays on the branch, because phones may see the old latest.json for some minutes."""
import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BRANCH, FOLDER = 'draft-data', 'v1/'
ENTRIES = ['heroes.json', 'info.json', 'model.bin', 'pictures.json']
MIN_MATCHES = 10000
NAME, MAIL = 'maiduchung2004', '267453516+maiduchung2004@users.noreply.github.com'


def git(repo, *args, data=None, env=None, ok=(0,)):
    done = subprocess.run(['git', '-C', repo, *args], input=data, capture_output=True, env={**os.environ, **(env or {})})
    if done.returncode not in ok:
        sys.exit(f'git {args[0]}: {done.stderr.decode("utf-8", "replace").strip()}')
    return done.stdout


def age(news):
    return news['last_day'], news['matches']


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--push', action='store_true')
    parser.add_argument('--allow-unchanged', action='store_true')
    parser.add_argument('--repo', default=ROOT)
    parser.add_argument('--data', default=os.path.join(ROOT, 'build', 'draft-data', 'v1'))
    args = parser.parse_args()
    with open(os.path.join(args.data, 'latest.json'), 'rb') as f:
        listed = f.read()
    news = json.loads(listed)
    if not re.fullmatch(r'data-[0-9a-f]{16}\.zip', news['file']):
        sys.exit('latest.json names another file')
    if int(news['matches']) < MIN_MATCHES:
        sys.exit(f"too few matches in latest.json: {news['matches']} < {MIN_MATCHES}")
    with open(os.path.join(args.data, news['file']), 'rb') as f:
        packed = f.read()
    if (len(packed), hashlib.sha256(packed).hexdigest()) != (news['size'], news['sha256']):
        sys.exit('latest.json does not match the zip: run phone_export.py again')
    with zipfile.ZipFile(io.BytesIO(packed)) as z:
        if sorted(z.namelist()) != ENTRIES:
            sys.exit(f'the zip holds {sorted(z.namelist())}, not {ENTRIES}')

    files, parent = {'latest.json': listed, news['file']: packed}, None
    if git(args.repo, 'ls-remote', '--heads', 'origin', BRANCH).strip():
        git(args.repo, 'fetch', '--no-tags', 'origin', f'refs/heads/{BRANCH}')
        parent = git(args.repo, 'rev-parse', 'FETCH_HEAD').decode().strip()
        old = json.loads(git(args.repo, 'cat-file', 'blob', f'{parent}:{FOLDER}latest.json'))
        if age(news) <= age(old):
            message = f"nothing to publish: the branch already has {old['matches']} matches to {old['last_day']}"
            if args.allow_unchanged:
                print(message)
                return
            sys.exit(message)
        files[old['file']] = git(args.repo, 'cat-file', 'blob', f"{parent}:{FOLDER}{old['file']}")
        print(f"now: {old['matches']} matches to {old['last_day']}")
    print(f"new: {news['matches']} matches to {news['last_day']}, {news['file']}, {news['size']} bytes")
    if not args.push:
        print('nothing pushed (add --push)')
        return

    with tempfile.TemporaryDirectory() as temp:
        index = {'GIT_INDEX_FILE': os.path.join(temp, 'index')}
        for name, data in files.items():
            blob = git(args.repo, 'hash-object', '-w', '--stdin', data=data).decode().strip()
            git(args.repo, 'update-index', '--add', '--cacheinfo', f'100644,{blob},{FOLDER}{name}', env=index)
        tree = git(args.repo, 'write-tree', env=index).decode().strip()
    who = {f'GIT_{role}_{field}': value for role in ('AUTHOR', 'COMMITTER') for field, value in (('NAME', NAME), ('EMAIL', MAIL))}
    commit = git(args.repo, 'commit-tree', tree, *(('-p', parent) if parent else ()), '-m',
                 f"Draft Helper match data to {news['last_day']}", env=who).decode().strip()
    git(args.repo, 'push', 'origin', f'{commit}:refs/heads/{BRANCH}')
    print(f'pushed {commit[:10]} to {BRANCH}')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
