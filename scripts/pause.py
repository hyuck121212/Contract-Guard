"""내가 띄운 학습 프로세스 일시정지/재개: pause.py suspend|resume <스크립트 이름>"""

import sys
import psutil

for p in psutil.process_iter(["cmdline"]):
    if any(a.endswith(sys.argv[2]) for a in (p.info["cmdline"] or [])) and "pause.py" not in " ".join(p.info["cmdline"]):
        getattr(p, sys.argv[1])()
        print(sys.argv[1], p.pid)
