"""生成一个"迷你复刻"GGUF：只有一个张量，但类型编号是私有的 148。

用途：在视频/演示里复现
    tensor 'blk.0.ffn_down_exps.weight' has invalid ggml type 148. should be in [0, 44)
而不必重新下载 54 GB 的真实模型。

原理：llama.cpp 在读"张量表"时就会校验类型编号，发现 >= 44 立刻报错退出，
      根本不会去读权重数据。所以一个几 MB 的假文件，就能复现一模一样的错误。
"""
import struct
from pathlib import Path

OUT = Path(__file__).with_name("private-type-148.gguf")
OUT.parent.mkdir(parents=True, exist_ok=True)


def w_string(buf: bytearray, s: str) -> None:
    b = s.encode("utf-8")
    buf += struct.pack("<Q", len(b)) + b


buf = bytearray()

# --- 文件头 ---
buf += b"GGUF"
buf += struct.pack("<I", 3)      # version
buf += struct.pack("<Q", 1)      # tensor_count
buf += struct.pack("<Q", 2)      # kv_count

# --- 元数据 ---
w_string(buf, "general.architecture")
buf += struct.pack("<I", 8)      # type = string
w_string(buf, "qwen4exp")

w_string(buf, "general.quantized_by")
buf += struct.pack("<I", 8)
w_string(buf, "demo (fake private type 148)")

# --- 张量信息 ---
w_string(buf, "blk.0.ffn_down_exps.weight")
buf += struct.pack("<I", 2)                  # n_dims
buf += struct.pack("<Q", 2560)               # dim0
buf += struct.pack("<Q", 640)                # dim1
buf += struct.pack("<I", 148)                # 私有类型编号
buf += struct.pack("<Q", 0)                  # offset

# --- 对齐到 32 字节，再放一点数据（loader 会在读张量表时就失败，数据只是让文件看起来像样）---
pad = (-len(buf)) % 32
buf += b"\x00" * pad
buf += b"\x00" * (1 << 20)                   # 1 MiB 占位

OUT.write_bytes(buf)
print(f"{OUT}  {len(buf):,} bytes")
