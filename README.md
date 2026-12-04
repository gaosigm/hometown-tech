# hometown-tech

Local-LLM tooling that exists because the error messages lied.

> 跑本地大模型时，被"模型文件加载失败，可能下载不完整，删除后重新下载"骗过很多次之后，写下来的几件小工具。
> 它们只做一件事：**让你在两分钟内弄清楚，模型到底能不能跑、文件到底是不是坏的。**

![chat page](docs/emoji-page.png)

## 为什么会有这些工具

一台 24 GB 显存的 AMD 上跑 Qwen3.8-Flash-Next，遇到过一个很典型的问题：

```
gguf_init_from_reader: tensor 'blk.0.ffn_down_exps.weight' has invalid ggml type 148. should be in [0, 44)
```

GUI 告诉我"可能下载不完整，删掉重下"。删了、重下了，错误一字不差。
真正的原因是：那个 GGUF 的专家权重用了**发行方自己扩展的私有量化类型**（`144 / 147 / 148 / 149`），
上游 llama.cpp 只认识 `0..43`，于是它在读**张量表**的时候就放弃了——根本没碰到权重数据。

要判断这件事，只需要看一眼文件头：架构是什么、张量用了哪些类型、偏移是否连续、最后一个张量是否正好收尾。
没有现成的命令行工具干这个，于是写了 `gguf_scan.py` / `gguf_layout.py` / `gguf_inspect.py`。

后来下载又卡在 0 字节：Hugging Face 的 CDN 域名在代理后面解析超时，单连接永远等不到第一个字节。
于是有了 `hf_fetch.ps1`（8 线程分段 + SHA-256 校验）。

再后来想让模型"有个能聊天的脸"，随手写了个玻璃拟态页面，结果发现本地推理服务的响应不带 CORS 头，
`file://` 打开直接被判 `Origin: null` → 403。于是有了 `web/emoji/serve.py`：把页面和 `/v1` 放在同一个源上。

完整的踩坑记录（含 Strata 草稿层、Gyro 私有格式的细节）在 **[TECH-NOTES.md](TECH-NOTES.md)**。

## 工具

| 工具 | 一句话 |
|---|---|
| **`gguf_scan.py`** | 打印 GGUF 的架构、张量数、**类型直方图**、自定义/私有类型、偏移是否连续 |
| **`gguf_layout.py`** | 检查偏移是否对齐、连续，最后一个张量是否正好结束在 EOF（判断截断） |
| **`gguf_inspect.py`** | 导出全部元数据（KV、量化信息、tokenizer 头部、私有键） |
| **`hf_fetch.ps1`** | Hugging Face 大文件下载器：8 连接分段 + 大小/SHA-256 校验，支持断点续传 |
| **`web/emoji/`** | 玻璃拟态聊天页（流式输出、表情栏），配同源代理，接本地 OpenAI 兼容服务 |

## 快速开始

```bash
# 这个文件到底能不能跑？
python gguf_scan.py model.gguf        # 看类型直方图：出现 >43 的类型就是私有格式
python gguf_layout.py model.gguf      # 看是否完整：最后一个张量应正好收尾
python gguf_inspect.py model.gguf     # 看元数据：架构、量化版本、私有键
```

```powershell
# HF 下载卡住时：8 线程 + 校验
.\hf_fetch.ps1 -Url 'https://huggingface.co/<repo>/resolve/<rev>/<file>' `
               -Size 1206140008 -Sha256 '<sha256>' -OutFile 'D:\models\<file>'
```

```powershell
# 聊天页：静态页 + /v1 代理，绕开 CORS
python web\emoji\serve.py     # 打开 http://127.0.0.1:8090/
```

## 输出长什么样

```text
$ python gguf_scan.py Qwen3.8-Flash-Next-Gyro-L-TQ3_0-noPLE.gguf
  gguf v3, tensors 1223, kv 76, arch qwen4exp, align 32
  standard types: {'F32': 389, 'Q8_0': 666, 'BF16': 24}
  custom types:   {148: 72, 149: 48, 147: 24}
  offsets monotonic: True, max offset 53,909,634,560
```

`custom types` 一栏非空 → 上游运行时（llama.cpp / LM Studio / 大多数 GUI）都读不了；
文件本身可能是**完整**的，只是格式不被支持。这正是"删了重下"永远解决不了的那类问题。

## 自己复现这个报错

仓库里带了一个 **1 MB 的迷你样本**：`examples/private-type-148.gguf`——只有一个张量，类型编号写成 `148`。
用任意 llama.cpp 的 `llama-server` / `llama-cli` 加载它，会得到和真实 54 GB 模型**一字不差**的报错
（llama.cpp 读张量表时就退出，根本不碰权重）：

```text
E gguf_init_from_reader: tensor 'blk.0.ffn_down_exps.weight' has invalid ggml type 148. should be in [0, 44)
E llama_model_load: error loading model: llama_model_loader: failed to load model from ...
```

而 `python gguf_scan.py examples/private-type-148.gguf` 会给出：

```text
custom types:   {148: 1}
```

生成脚本 `examples/make_private_type_gguf.py` 只要几毫秒就能造一个，改改类型编号还能复现其它私有格式。

## 目录

```
gguf_scan.py        GGUF 体检：类型直方图、架构、偏移
gguf_layout.py      布局与截断检查
gguf_inspect.py     全部元数据
hf_fetch.ps1        并行下载 + SHA-256
web/emoji/          聊天页 + 同源代理 + 自测脚本
TECH-NOTES.md       踩坑记录（Gyro 私有类型、Strata 草稿层、HF CDN DNS）
docs/               截图
```

## 兼容性

- Python 3.9+（只用标准库）
- PowerShell 7 / Windows PowerShell 5.1（`hf_fetch.ps1` 需要 `curl.exe`，Windows 10+ 自带）
- 聊天页：任何 OpenAI 兼容的本地服务（llama.cpp、Strata、LM Studio、vLLM…）
- 仅在 Windows 11 + AMD RDNA3 上实测过；其它平台理论上可用，欢迎 issue 反馈

## 许可

MIT，见 [LICENSE](LICENSE)。工具本身不附带任何模型权重。
