import importlib
import os


def limit(threads):
    """Call before anything imports numpy: OpenBLAS reserves about 30 MB of memory per thread and reads the variable
    only when it is loaded. The variable is put back so child processes keep their own thread count."""
    before = os.environ.get('OPENBLAS_NUM_THREADS')
    os.environ['OPENBLAS_NUM_THREADS'] = str(threads)
    try:
        importlib.import_module('numpy')
    finally:
        if before is None:
            del os.environ['OPENBLAS_NUM_THREADS']
        else:
            os.environ['OPENBLAS_NUM_THREADS'] = before
