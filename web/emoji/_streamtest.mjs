// 用 Node 复刻页面里那段流式解析，验证 8090 代理 + SSE 解析是否正常
const MODEL = 'qwen3.8-flash-next-custom-swift-flash-next';

async function ask(userText, thinking = false) {
  const t0 = Date.now();
  let ttft = null;
  const body = {
    model: MODEL,
    messages: [{ role: 'user', content: userText }],
    max_tokens: 200,
    temperature: 0.7,
    stream: true,
  };
  if (!thinking) body.chat_template_kwargs = { enable_thinking: false };

  const res = await fetch('http://127.0.0.1:8090/v1/chat/completions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok || !res.body) throw new Error('HTTP ' + res.status);

  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = '';
  let answer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, idx).trim();
      buf = buf.slice(idx + 1);
      if (!line.startsWith('data:')) continue;
      const payload = line.slice(5).trim();
      if (!payload || payload === '[DONE]') continue;
      let j;
      try { j = JSON.parse(payload); } catch { continue; }
      const d = (j.choices && j.choices[0] && j.choices[0].delta) || {};
      if (d.content) {
        if (ttft === null) ttft = Date.now() - t0;
        answer += d.content;
      }
    }
  }
  const total = Date.now() - t0;
  console.log(`[${thinking ? '思考开' : '思考关'}] 首字 ${ttft} ms, 总 ${total} ms, ${answer.length} 字`);
  console.log('   →', answer.slice(0, 60).replace(/\n/g, ' '));
}

(async () => {
  await ask('用一句话介绍一下你自己。', false);
  await ask('用一句话介绍一下你自己。', true);
})();
