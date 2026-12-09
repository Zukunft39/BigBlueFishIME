import os

# 在 numpy / OpenBLAS 初始化前限制线程数，避免默认线程池吃掉数百 MB 私有内存
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
