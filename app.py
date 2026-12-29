"""FP&A Forecasting and Scenario Engine - Streamlit page (loader)."""
import os
_HERE = os.path.dirname(os.path.abspath(__file__))
def _load(name):
    path = os.path.join(_HERE, name)
    with open(path, "r", encoding="utf-8") as f:
        code = f.read()
    exec(compile(code, path, "exec"), globals())
_load("_app_part1.py")
_load("_app_part2.py")
_load("_app_stock.py")
_load("_app_extensions.py")
