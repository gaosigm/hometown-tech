import struct, os, collections, math, sys

if len(sys.argv) < 2:
    sys.exit("用法: python gguf_layout.py <文件.gguf>\n"
             "  检查张量偏移是否连续/对齐，以及最后一个张量是否正好结束在文件末尾（判断截断）")
path = sys.argv[1]
size = os.path.getsize(path)

class R:
    def __init__(s,f): s.f=f
    def read(s,n):
        b=s.f.read(n); assert len(b)==n; return b
    def u32(s): return struct.unpack('<I',s.read(4))[0]
    def u64(s): return struct.unpack('<Q',s.read(8))[0]
    def string(s): return s.read(s.u64()).decode('utf-8','replace')
    def value(s,t):
        if t in (0,1,7): return s.read(1)[0]
        if t==2: return struct.unpack('<H',s.read(2))[0]
        if t==3: return struct.unpack('<h',s.read(2))[0]
        if t==4: return s.u32()
        if t==5: return struct.unpack('<i',s.read(4))[0]
        if t==6: return struct.unpack('<f',s.read(4))[0]
        if t==8: return s.string()
        if t==9:
            et=s.u32(); n=s.u64(); return [s.value(et) for _ in range(n)]
        if t==10: return s.u64()
        if t==11: return struct.unpack('<q',s.read(8))[0]
        if t==12: return struct.unpack('<d',s.read(8))[0]
        raise ValueError(t)

BLOCK = {0:(1,4),1:(1,2),2:(32,18),3:(32,20),6:(32,22),7:(32,24),8:(32,34),9:(32,36),
 10:(256,84),11:(256,110),12:(256,144),13:(256,176),14:(256,210),15:(256,292),30:(1,2)}

with open(path,'rb') as f:
    r=R(f); assert r.read(4)==b'GGUF'
    ver=r.u32(); nt=r.u64(); nkv=r.u64()
    kv={}
    for _ in range(nkv):
        k=r.string(); t=r.u32(); kv[k]=r.value(t)
    ts=[]
    for _ in range(nt):
        nm=r.string(); nd=r.u32(); dims=[r.u64() for _ in range(nd)]
        ts.append((nm,dims,r.u32(),r.u64()))
    align=kv.get('general.alignment',32); hdr=f.tell(); ds=hdr+((-hdr)%align)

print(f"data_start={ds:,} file={size:,} data_bytes={size-ds:,}")

# per custom type: layer ranges
per = collections.defaultdict(set)
counts = collections.Counter()
for nm, dims, tt, off in ts:
    if tt >= 45:
        counts[tt] += 1
        try:
            per[tt].add(int(nm.split('.')[1]))
        except (IndexError, ValueError):
            pass
for tt in sorted(per):
    L = sorted(per[tt])
    span = f"{L[0]}..{L[-1]}" if L else "n/a"
    print(f"type {tt}: layers {span} ({len(L)} layers, {counts[tt]} tensors)")

# last tensor: compute expected size
last = max(ts, key=lambda t:t[3])
nm,dims,tt,off = last
print("last tensor:", nm, dims, "type", tt, "off", f"{off:,}")
n = math.prod(dims)
if tt in BLOCK:
    blk,bs = BLOCK[tt]
    assert n % blk == 0
    nbytes = n//blk*bs
    end = ds+off+nbytes
    print(f"  expected bytes {nbytes:,} -> end {end:,}  (file {size:,}, diff {size-end:,})")
else:
    print(f"  type {tt} unknown; remaining bytes to EOF = {size-ds-off:,}")

# check all known-type tensors are contiguous and consistent
prev_end = None
ok = True
for nm,dims,tt,off in sorted(ts, key=lambda t:t[3]):
    if tt not in BLOCK: continue
    n=math.prod(dims); blk,bs=BLOCK[tt]
    if n % blk: print("  MISALIGNED elems", nm); ok=False; continue
    end = off + n//blk*bs
    if prev_end is not None and off != prev_end:
        print(f"  GAP/OVERLAP before {nm}: off {off:,} vs prev_end {prev_end:,}")
        ok=False
    prev_end = end
print("known-type tensors contiguous:", ok, "last known end:", f"{prev_end:,}" if prev_end is not None else "n/a (no known types, contiguity skipped)")
