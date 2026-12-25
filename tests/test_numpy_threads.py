import ast
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import hub  # noqa: E402

COUNT = """
import ctypes, glob, os, sys
sys.path.insert(0, 'shared')
import numpy_threads
numpy_threads.limit(1)
import numpy
blas = ctypes.CDLL(glob.glob(os.path.join(os.path.dirname(numpy.__file__) + '.libs', 'libscipy_openblas*.dll'))[0])
print(blas.scipy_openblas_get_num_threads64_(), os.environ.get('OPENBLAS_NUM_THREADS'))
"""


class NumpyThreads(unittest.TestCase):
    def count(self, variable=None):
        env = {k: v for k, v in os.environ.items() if k != 'OPENBLAS_NUM_THREADS'}
        if variable:
            env['OPENBLAS_NUM_THREADS'] = variable
        done = subprocess.run([sys.executable, '-c', COUNT], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60,
                              creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def test_one_thread_and_the_variable_is_put_back(self):
        self.assertEqual(self.count(), '1 None')
        self.assertEqual(self.count('3'), '1 3')

    def test_every_tool_sets_the_limit_before_it_loads_numpy(self):
        """Read from the source: importing the tools here would load their adb layer without its guard."""
        for script in hub.SCRIPTS:
            if not script.endswith('/app.py'):
                continue
            with open(os.path.join(ROOT, script), encoding='utf-8') as f:
                body = ast.parse(f.read()).body
            limits = [i for i, node in enumerate(body) if ast.unparse(node).startswith('numpy_threads.limit(')]
            wanted = 'READ_THREADS' if script.startswith('draft-helper/') else '1'
            with self.subTest(script):
                self.assertEqual([ast.unparse(body[i]) for i in limits], [f'numpy_threads.limit({wanted})'])
                names = [a.name for node in body[:limits[0]] if isinstance(node, ast.Import) for a in node.names]
                names += [node.module for node in body[:limits[0]] if isinstance(node, ast.ImportFrom)]
                early = [n for n in names if n.split('.')[0] not in sys.stdlib_module_names]
                self.assertEqual(early, ['numpy_threads'])

    def test_the_hub_itself_loads_no_numpy(self):
        """In the exe a tool starts inside hub.py, so numpy loaded there would come before the tool's limit."""
        done = subprocess.run([sys.executable, '-c', "import sys, hub; print('numpy' in sys.modules)"], cwd=ROOT,
                              capture_output=True, text=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(done.stdout.strip(), 'False', done.stderr)


if __name__ == '__main__':
    unittest.main()
