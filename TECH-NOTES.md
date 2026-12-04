# TECH-NOTES

Field notes from running local models on Windows + AMD (RDNA3, 24 GB) — the things that were not obvious.

---

## 1. "invalid ggml type N. should be in [0, 44)" means unsupported format, not a broken download

```
gguf_init_from_reader: tensor 'blk.0.ffn_down_exps.weight' has invalid ggml type 148. should be in [0, 44)
```

- `44` is `GGML_TYPE_COUNT` in upstream ggml: types `0..43` are the ones that build knows.
- A type id above that range was written by a **fork's custom quantiser**. No upstream runtime can read it.
- The loader fails while reading the **tensor table**; it never touches the weights, so "download incomplete"
  messages from GUI wrappers are usually wrong.

How to tell the two cases apart:

```bash
python gguf_scan.py model.gguf     # type histogram + custom types + offsets
python gguf_layout.py model.gguf   # does the last tensor end exactly at EOF?
```

and compare the file against the publisher's LFS metadata (`size`, `lfs.oid` = sha256) — e.g.
`https://huggingface.co/api/models/<repo>/tree/<rev>`.

## 2. Case study: agentionai "Gyro" quants

Gyro-S/M/L (`Qwen3.8-Flash-Next-Gyro-*`) store routed experts as **trellis-coded blocks in a Hadamard-rotated
basis** (their "APR" rotor). The experts use private ggml types — `144`, `147`, `148`, `149` in the files we checked —
and the `TQ1_0` / `TQ2_0` / `TQ3_0` in the file names are only **size classes**, not standard GGML types.

Consequences:

- LM Studio, LocModel and upstream llama.cpp reject them at load time with the error above.
- The runtimes that do read them: [Strata](https://github.com/Niko1221/Strata) (≥ 0.2.10 for the 50 GiB file),
  `agentionai/llama.cpp` (GitLab), `halo-box/strix-llama.cpp`.
- The `-noPLE` variants need an extra n-gram table via `--ple` (published separately by Delgon), and are **not**
  accepted by Strata's `--model-path`: it only recognises its own pinned catalogue files.

Also note: Strata's `--model-path` refuses custom builds it does not know with
`these files cannot be used as they are (this is not a model size Strata knows)` — a filename match is not enough.

## 3. Strata: drafter layers

`strata launch --drafting auto` on a **custom** model goes down the MTP path and needs a prepared runtime:

```
mtp: cannot open <data>\mtp\rt/dense.txt (run tools/mtp_rt.py)
```

Build it from an MTP GGUF you already have:

```powershell
$py = 'C:\...\Strata\terminal\0.1.73\python\python.exe'
& $py 'C:\...\Strata\terminal\0.1.73\tools\mtp_rt.py' --gguf 'mtp-q2_0.gguf' --out 'D:\Strata-data\mtp\rt'
Copy-Item 'C:\...\Strata\terminal\0.1.73\data\draft_vocab.bin' 'D:\Strata-data\mtp\rt\draft_vocab.bin'
```

DFlash2 is a separate download (`strata drafting fetch`). It accepts a pre-placed file if the size and SHA-256 match
(`dflash2\src\model.safetensors`), which is handy when Hugging Face is unreachable:

- repo `incoai/Qwen3.8-Flash-Next-DFlash2`, file `model.safetensors`
- 1,206,140,008 bytes, sha256 `d6723f2a359eaf33ec0c95f22ae8edda896774020c552296a85e1913b4d3186f`

Measured on an RX 7900 XTX (24 GB), Qwen3.8-Flash-Next Q2_0, 32K context: 40–45 tok/s without a drafter,
**77–87 tok/s** with the MTP draft (acceptance ≈ 55%). Drafting also pins the server to a single request at a time.

## 4. Hugging Face CDN domains failing to resolve behind a proxy

Symptom: downloads stop at 0 bytes; `us.aws.cdn.hf.co` etc. fail to resolve; the proxy log shows

```
router: dns.go:71 process DNS packet: dns Exchange canceled :us.aws.cdn.hf.co   (10.0s)
```

Cause: the proxy was resolving proxied domains **through the node** (DoH to 1.1.1.1 / 8.8.8.8 / dns.google).
When the node is slow, those queries time out and the download never starts.

Fix that worked: switch the client's proxy-DNS mode from *resolve through proxy* to **FakeIP** (the client answers
locally with a fake address and carries the domain to the proxy). Do **not** switch to plain "direct" resolution —
the real CDN IPs then get dialled directly and TLS handshakes fail (`schannel: failed to receive handshake`).

Belt and braces: `hf_fetch.ps1` downloads with 8 parallel ranges and verifies SHA-256, so a stalled single connection
is never fatal.

## 5. Misc

- `strata`'s own web UI lives inside the binary: there is no static directory on disk to drop files into.
- Long-running commands piped through PowerShell's `Out-String` buffer until the process exits — redirect to a file
  and tail it instead, or you see no progress.
- On Windows, the HIP engine package ships its own HIP runtime; no ROCm/HIP SDK install is needed.
