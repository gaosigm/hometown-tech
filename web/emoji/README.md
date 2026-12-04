# 表情包聊天页（接本机模型）

一个玻璃拟态风格的聊天页：流式输出、默认关闭"深度思考"、可勾选开启，右侧有快捷表情栏。

## 文件

| 文件 | 说明 |
|---|---|
| `index.html` | 页面本身（流式 SSE、逐字显示） |
| `serve.py` | 8090 静态服务 + `/v1` 代理到 `127.0.0.1:8080`（同源，绕开 CORS） |
| `启动.bat` | 双击：起服务并自动打开浏览器 |
| `_streamtest.mjs` | 命令行自测（Node）：验证代理和 SSE 解析 |

## 为什么要多一层 8090

很多本地推理服务（llama.cpp 的 `llama-server`、Strata 等）对跨域请求不友好：响应不带
`Access-Control-Allow-Origin`，用 `file://` 打开页面还会被判成 `Origin: null` 直接 403。
`serve.py` 把页面和 `/v1` 放在同一个源上，页面里直接 `fetch('/v1/chat/completions')`，就不存在跨域问题。

## 启动 / 停止

```powershell
# 启动（或双击 启动.bat）
python serve.py

# 停止：关掉那个 python 进程，或
Get-NetTCPConnection -LocalPort 8090 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess }
```

服务只监听 `127.0.0.1`，局域网访问不到。

## 换模型

改 `index.html` 里的 `const MODEL = '...'`，填 `/v1/models` 里列出的 id 即可：

```powershell
curl.exe http://127.0.0.1:8080/v1/models
```

## 自测

```powershell
node _streamtest.mjs
```
