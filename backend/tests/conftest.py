import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="buslatch-test-")
os.environ.setdefault("数据目录", _tmp)
