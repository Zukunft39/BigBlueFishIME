"""从任何目录启动桌宠（开机自启用）。"""
import os
import runpy
import sys

here = os.path.dirname(os.path.abspath(__file__))
os.chdir(here)
sys.path.insert(0, here)
runpy.run_module("pet", run_name="__main__")
