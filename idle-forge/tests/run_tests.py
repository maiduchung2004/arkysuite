"""Each test file runs in its own process: tests patch app / forge functions at module level.
Optional args run only the files whose name contains one of them."""
import glob
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(HERE)
TIMEOUT = 1200


def main(args):
    quick = '--quick' in args
    names = [a for a in args if a != '--quick']
    files = sorted(glob.glob(os.path.join(HERE, 'test_*.py')))
    if quick:
        files = [f for f in files if os.path.basename(f) != 'test_loop.py']
    if names:
        files = [f for f in files if any(a in os.path.basename(f) for a in names)]
    if not files:
        print('no test file matches', args)
        return False
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    failed = []
    for path in files:
        name = os.path.basename(path)
        print(f'=== {name}', flush=True)
        t0 = time.time()
        try:
            code = subprocess.run([sys.executable, path], cwd=TOOL, env=env, timeout=TIMEOUT).returncode
        except subprocess.TimeoutExpired:
            code = 'timeout'
        print(f'=== {name}: {"OK" if code == 0 else f"FAIL ({code})"} in {time.time() - t0:.1f} s', flush=True)
        if code != 0:
            failed.append(name)
    print(f'\n{len(files) - len(failed)}/{len(files)} test files passed' + (f'; failed: {", ".join(failed)}' if failed else ''))
    return not failed


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(0 if main(sys.argv[1:]) else 1)
