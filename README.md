# hometown-tech

A few small tools that came out of running local LLMs (Qwen3.8-Flash-Next and friends) on consumer AMD hardware.
Most of them exist because llama.cpp / LM Studio / LocModel said *"model file is probably incomplete, download it again"*
when the real problem was something else entirely.

| Tool | What it does |
|---|---|
| `gguf_scan.py` | Print a GGUF's architecture, tensor count, **tensor-type histogram**, offset sanity, and custom/private types |
| `gguf_layout.py` | Check tensor offsets are contiguous/aligned and that the last tensor ends exactly at EOF (i.e. no truncation) |
| `gguf_inspect.py` | Dump every metadata key/value (architecture, quantisation, tokenizer header, private keys) |
| `hf_fetch.ps1` | 8-connection parallel range downloader for Hugging Face files, with size + SHA-256 verification |
| `web/emoji/` | A small chat page (glassmorphism bubbles, emoji bar) wired to a local OpenAI-compatible server, with a same-origin proxy to avoid CORS |

## Quick start

```bash
python gguf_scan.py model.gguf        # is this file even loadable?
python gguf_layout.py model.gguf      # is it complete, or truncated?
python gguf_inspect.py model.gguf     # what does the header actually say?
```

```powershell
# when a HF download stalls behind a proxy: parallel + checksum-verified
.\hf_fetch.ps1 -Url 'https://huggingface.co/<repo>/resolve/<rev>/<file>' `
               -Size 1206140008 -Sha256 '<sha256>' -OutFile 'D:\models\<file>'
```

```powershell
# the chat page: serves a static page and proxies /v1 to a local server
python web\emoji\serve.py     # then open http://127.0.0.1:8090/
```

## Why `gguf_scan.py` exists

A GGUF can be perfectly complete and still refuse to load:

```
gguf_init_from_reader: tensor 'blk.0.ffn_down_exps.weight' has invalid ggml type 148. should be in [0, 44)
```

`148` is not a standard GGML type; it is a private quantisation type written by a custom quantiser.
Upstream llama.cpp (and anything built on it) does not know it, so it aborts while reading the tensor table —
long before it ever looks at the data. Re-downloading the file changes nothing.

`gguf_scan.py` prints the type histogram so you can tell "unsupported format" apart from "broken download"
in a couple of seconds. See `TECH-NOTES.md` for the details and for a concrete case.

## Licence

MIT — see `LICENSE`.
