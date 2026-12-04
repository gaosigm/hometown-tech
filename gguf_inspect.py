import struct, sys, os, collections

GGML_TYPE_NAMES = {
    0:"F32",1:"F16",2:"Q4_0",3:"Q4_1",6:"Q5_0",7:"Q5_1",8:"Q8_0",9:"Q8_1",
    10:"Q2_K",11:"Q3_K",12:"Q4_K",13:"Q5_K",14:"Q6_K",15:"Q8_K",
    16:"IQ2_XXS",17:"IQ2_XS",18:"IQ3_XXS",19:"IQ1_S",20:"IQ4_NL",21:"IQ3_S",
    22:"IQ2_S",23:"IQ4_XS",24:"I8",25:"I16",26:"I32",27:"I64",28:"F64",
    29:"IQ1_M",30:"BF16",31:"Q4_0_4_4",32:"Q4_0_4_8",33:"Q4_0_8_8",
    34:"TQ1_0",35:"TQ2_0",36:"IQ4_NL_4_4",37:"IQ4_NL_4_8",38:"IQ4_NL_8_8",
    39:"MXFP4",40:"Q2_0",
}

TYPE_NAMES_V2 = {0:"u8",1:"i8",2:"u16",3:"i16",4:"u32",5:"i32",6:"f32",7:"bool",8:"str",9:"array",10:"u64",11:"i64",12:"f64"}

class R:
    def __init__(self, f):
        self.f=f
    def read(self,n):
        b=self.f.read(n)
        if len(b)!=n:
            raise EOFError(f"wanted {n} bytes at {self.f.tell()-len(b)}, got {len(b)}")
        return b
    def u16(self): return struct.unpack('<H',self.read(2))[0]
    def u32(self): return struct.unpack('<I',self.read(4))[0]
    def u64(self): return struct.unpack('<Q',self.read(8))[0]
    def string(self):
        n=self.u64()
        if n > 50_000_000: raise ValueError(f"crazy string len {n} at {self.f.tell()}")
        return self.read(n).decode('utf-8','replace')
    def value(self,t,depth=0):
        if t==0: return self.read(1)[0]
        if t==1: return self.read(1)[0] != 0
        if t==2: return self.u16()
        if t==3: return struct.unpack('<h',self.read(2))[0]
        if t==4: return self.u32()
        if t==5: return struct.unpack('<i',self.read(4))[0]
        if t==6: return struct.unpack('<f',self.read(4))[0]
        if t==7: return self.read(1)[0] != 0
        if t==8: return self.string()
        if t==9:
            et=self.u32(); n=self.u64()
            if depth>1: raise ValueError("nested array")
            return ('array', et, n, [self.value(et, depth+1) for _ in range(n)])
        if t==10: return self.u64()
        if t==11: return struct.unpack('<q',self.read(8))[0]
        if t==12: return struct.unpack('<d',self.read(8))[0]
        raise ValueError(f"unknown value type {t} at {self.f.tell()}")

def show(v):
    if isinstance(v, tuple) and v[0]=='array':
        _,et,n,vals = v
        preview = ', '.join(repr(x) for x in vals[:6])
        if n>6: preview += ', ...'
        return f"[array {n} x {TYPE_NAMES_V2.get(et,et)}] {preview}"
    s=repr(v)
    return s if len(s)<=200 else s[:200]+'...'

path=sys.argv[1]
size=os.path.getsize(path)
out=[]
def p(*a):
    out.append(' '.join(str(x) for x in a))

p(f"file: {path}")
p(f"size: {size:,} bytes ({size/2**30:.2f} GiB)")
with open(path,'rb') as f:
    r=R(f)
    magic=r.read(4)
    p("magic:", magic)
    if magic!=b'GGUF': sys.exit("not a GGUF file")
    version=r.u32(); n_tensors=r.u64(); n_kv=r.u64()
    p(f"version: {version}, tensors: {n_tensors}, kv pairs: {n_kv}")
    kv={}
    for i in range(n_kv):
        k=r.string(); t=r.u32(); v=r.value(t); kv[k]=v
    p("--- metadata ---")
    for k,v in kv.items():
        p(f"  {k} = {show(v)}")
    tensors=[]
    for i in range(n_tensors):
        name=r.string(); nd=r.u32()
        dims=[r.u64() for _ in range(nd)]
        tt=r.u32(); off=r.u64()
        tensors.append((name,dims,tt,off))
    align=kv.get('general.alignment',32)
    end_hdr=f.tell()
    data_start = end_hdr + ((-end_hdr)%align)
    p(f"header end: {end_hdr:,}, data_start: {data_start:,}, alignment: {align}")
    types=collections.Counter(t[2] for t in tensors)
    p("--- type histogram ---")
    for t,c in sorted(types.items()):
        p(f"  type {t} ({GGML_TYPE_NAMES.get(t,'UNKNOWN/CUSTOM')}): {c} tensors")
    bad=[t for t in tensors if t[2]>=45]
    p(f"--- tensors with type >= 45: {len(bad)} ---")
    for t in bad[:50]:
        p("  BAD:", t)
    p("--- first 30 tensors ---")
    for name,dims,tt,off in tensors[:30]:
        p(f"  {name:50s} dims={dims} type={tt}({GGML_TYPE_NAMES.get(tt,'?')}) off={off:,}")
    p("--- last 5 tensors ---")
    for name,dims,tt,off in tensors[-5:]:
        p(f"  {name:50s} dims={dims} type={tt}({GGML_TYPE_NAMES.get(tt,'?')}) off={off:,}")
    # tensor names containing exps
    p("--- ffn_down_exps entries ---")
    for name,dims,tt,off in tensors:
        if 'ffn_down_exps' in name:
            p(f"  {name:50s} dims={dims} type={tt} off={off:,}")

txt='\n'.join(out)
open(sys.argv[2] if len(sys.argv)>2 else 'gguf_report.txt','w',encoding='utf-8').write(txt)
print(txt[:6000])
