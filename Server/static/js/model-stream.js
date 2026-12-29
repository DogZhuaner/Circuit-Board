// POST supports both JSON prompts and multipart diagram uploads.
async function streamModel(url, input, onEvent, {controller = new AbortController(), idleMs = 100000} = {}) {
  const headers = {Accept: 'application/x-ndjson'};
  let body = input;
  if (!(input instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(input);
  }
  let timer;
  function resetTimeout() {
    clearTimeout(timer);
    timer = setTimeout(() => controller.abort(), idleMs);
  }
  const cancel = () => controller.abort();
  window.addEventListener('pagehide', cancel);
  resetTimeout();
  try {
    const response = await fetch(url, {method: 'POST', headers, body, signal: controller.signal, cache: 'no-store'});
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.message || data.error || '模型请求失败，请重试。');
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let pending = '';
    while (true) {
      const {value, done} = await reader.read();
      if (done) throw new Error('模型输出中断，请重试。');
      resetTimeout();
      pending += decoder.decode(value, {stream: true});
      const lines = pending.split('\n');
      pending = lines.pop();
      for (const line of lines) {
        if (!line.trim()) continue;
        const event = JSON.parse(line);
        if (event.error) throw new Error(event.error);
        if (event.done) return event;
        onEvent(event);
      }
    }
  } catch (error) {
    if (controller.signal.aborted) throw new Error('生成已取消或响应超时，请重试。');
    controller.abort();
    if (error instanceof TypeError) throw new Error('网络连接失败，请重试。');
    if (error instanceof SyntaxError) throw new Error('模型响应格式异常，请重试。');
    throw error;
  } finally {
    clearTimeout(timer);
    window.removeEventListener('pagehide', cancel);
  }
}
