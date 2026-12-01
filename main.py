"""源码直接启动入口（无需安装为包）。

使用方法：
    .\\.venv\\Scripts\\python.exe main.py
或：
    python main.py --demo
"""

from hearttrace.app import main

if __name__ == "__main__":
    raise SystemExit(main())
