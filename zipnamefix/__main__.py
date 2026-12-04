"""允许 `python -m zipnamefix` 调用。"""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
