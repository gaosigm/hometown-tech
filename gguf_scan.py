import struct, sys, os, collections

TYPE_NAMES = {0:"F32",1:"F16",2:"Q4_0",3:"Q4_1",6:"Q5_0",7:"Q5_1",8:"Q8_0",9:"Q8_1",
 10:"Q2_K",11:"Q3_K",12:"Q4_K",13:"Q5_K",14:"Q6_K",15:"Q8_K",16:"IQ2_XXS",17:"IQ2_XS",
 18:"IQ3_XXS",19:"IQ1_S",20:"IQ4_NL",21:"IQ3_S",22:"IQ2_S",23:"IQ4_XS",24:"I8",25:"I16",
 26:"I32",27:"I64",28:"F64",29:"IQ1_M",30:"BF16",31:"Q4_0_4_4",32:"Q4_0_4_8",33:"Q4_0_8_8",
 34:"TQ1_0",35:"TQ2_0",36:"IQ4_NL_4_4",37:"IQ4_NL_4_8",38:"IQ4_NL_8_8",39:"MXFP4",40:"Q2_0"}

class R:
    def __init__(s,f): s.f=f
    def read(s,n):
        b=s.f.read(n)
        if len(b)!=n: raise EOFError(f"short read at {s.f.tell()-len(b)}: {len(b)}/{n}")
        return b
    def u32(s): return struct.unpack('<I',s.read(4))[0]
    def u64(s): return struct.unpack('<Q',s.read(8))[0]
    def string(s): return s.read(s.u64()).decode('utf-8','replace')
    def value(s,t):
        if t in (0,1,7): return s.read(1)[0]
        if t in (2,): return struct.unpack('<H',s.read(2))[0]
        if t==3: return struct.unpack('<h',s.read(2))[0]
        if t in (4,): return s.u32()
        if t==5: return struct.unpack('<i',s.read(4))[0]
        if t==6: return struct.unpack('<f',s.read(4))[0]
        if t==8: return s.string()
        if t==9:
            et=s.u32(); n=s.u64()
            vals=[s.value(et) for _ in range(n)]
            return vals
        if t==10: return s.u64()
        if t==11: return struct.unpack('<q',s.read(8))[0]
        if t==12: return struct.unpack('<d',s.read(8))[0]
        raise ValueError(f"bad kv type {t} at {s.f.tell()}")

def inspect(path):
    size=os.path.getsize(path)
    print("="*100)
    print(f"{path}\n  size {size:,} ({size/2**30:.2f} GiB)")
    with open(path,'rb') as f:
        r=R(f)
        if r.read(4)!=b'GGUF':
            print("  NOT GGUF"); return
        ver=r.u32(); nt=r.u64(); nkv=r.u64()
        kv={}
        for _ in range(nkv):
            k=r.string(); t=r.u32(); kv[k]=r.value(t)
        ts=[]
        for _ in range(nt):
            nm=r.string(); nd=r.u32(); dims=[r.u64() for _ in range(nd)]
            ts.append((nm,dims,r.u32(),r.u64()))
        align=kv.get('general.alignment',32); hdr=f.tell(); ds=hdr+((-hdr)%align)
    print(f"  gguf v{ver}, tensors {nt}, kv {nkv}, arch {kv.get('general.architecture')}, align {align}")
    print(f"  header {hdr:,}, data_start {ds:,}, offset-space {size-ds:,}")
    c=collections.Counter(t[2] for t in ts)
    std={k:v for k,v in c.items() if k<45}; cust={k:v for k,v in c.items() if k>=45}
    print(f"  standard types: { {TYPE_NAMES.get(k,k):v for k,v in sorted(std.items())} }")
    print(f"  custom types:   {cust}")
    offs=[t[3] for t in ts]
    print(f"  offsets monotonic: {all(a<=b for a,b in zip(offs,offs[1:]))}, max offset {max(offs):,}")
    print(f"  end of last offset vs data area: {ds+max(offs):,} / file {size:,}  -> gap {size-ds-max(offs):,} bytes")
    print(f"  offset alignment (mod32): {sorted(set(o%32 for o in offs))}")
    # names of custom-type tensors grouped by type
    for ct in sorted(cust):
        names=[t[0] for t in ts if t[2]==ct]
        print(f"  type {ct}: {len(names)} tensors, e.g. {names[:3]}")

for p in sys.argv[1:]:
    try:
        inspect(p)
    except Exception as e:
        print("="*100); print(p); print("  ERROR:", type(e).__name__, e)
