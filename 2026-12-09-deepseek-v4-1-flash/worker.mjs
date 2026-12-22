const upstreams = {
  "/deepseek": ["https://api.deepseek.com/v1/chat/completions", "deepseek-flash"],
  "/fpt": ["https://token-api.fpt.ai/v1/chat/completions", "VN:DeepSeek-V4.1-Flash"],
};

function json(data, status = 200) {
  return Response.json(data, { status, headers: { "Cache-Control": "no-store" } });
}

async function isAuthorized(request, env) {
  if (!(Date.now() < Date.parse(env.EXPIRES_AT))) return false;
  const key = request.headers.get("X-Benchmark-Key") ?? "";
  if (!/^[a-f0-9]{64}$/.test(key)) return false;
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key));
  const hex = Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, "0")).join("");
  return hex === env.GATE_HASH;
}

async function readStream(body, result, elapsed) {
  const reader = body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let event = [];
  try {
    while (!result.done_marker && !result.error) {
      const { value, done } = await reader.read();
      if (done) break;
      const receivedAt = elapsed();
      buffer += value;
      let end;
      while ((end = buffer.indexOf("\n")) >= 0) {
        const line = buffer.slice(0, end).replace(/\r$/, "");
        buffer = buffer.slice(end + 1);
        if (line.startsWith("data:")) {
          event.push(line.slice(5).replace(/^ /, ""));
          continue;
        }
        if (line !== "" || event.length === 0) continue;
        const data = event.join("\n");
        event = [];
        if (data === "[DONE]") {
          result.done_marker = true;
          break;
        }
        const chunk = JSON.parse(data);
        if (!chunk || typeof chunk !== "object" || chunk.error) {
          result.error = "provider_sse_error";
          break;
        }
        result.reported_model = chunk.model ?? result.reported_model;
        result.system_fingerprint = chunk.system_fingerprint ?? result.system_fingerprint;
        result.usage = chunk.usage ?? result.usage;
        for (const choice of chunk.choices ?? []) {
          const delta = choice.delta ?? {};
          if (delta.reasoning_content) result.reasoning_observed = true;
          if (typeof delta.content === "string" && delta.content.length) {
            if (result.first_content_ms === null && delta.content.trim()) {
              result.first_content_ms = receivedAt;
            }
            result.last_content_ms = receivedAt;
            result.answer += delta.content;
          }
          result.finish_reason = choice.finish_reason ?? result.finish_reason;
        }
      }
    }
    if (!result.done_marker && (event.length || buffer.trim())) result.error ??= "truncated_sse_event";
  } finally {
    result.complete_ms = elapsed();
    try { await reader.cancel(); } catch { /* Preserve the measured stream result. */ }
  }
}

async function measure(target, authorization, body, colo) {
  const result = {
    colo, status: null, error: null, reported_model: null, system_fingerprint: null,
    first_content_ms: null, last_content_ms: null, complete_ms: null,
    finish_reason: null, done_marker: false, reasoning_observed: false, usage: null, answer: "",
  };
  const start = performance.now();
  const elapsed = () => performance.now() - start;
  try {
    const response = await fetch(target, {
      method: "POST", body, redirect: "error", signal: AbortSignal.timeout(20_000),
      headers: { Authorization: authorization, "Content-Type": "application/json", Accept: "text/event-stream" },
    });
    result.status = response.status;
    const type = response.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase();
    if (response.status !== 200) result.error = `http_${response.status}`;
    else if (type !== "text/event-stream" || !response.body) result.error = "response_is_not_sse";
    if (result.error) {
      result.complete_ms = elapsed();
      try { await response.body?.cancel(); } catch { /* Preserve the upstream status. */ }
    } else {
      await readStream(response.body, result, elapsed);
    }
  } catch (error) {
    result.error = error.name === "TimeoutError" ? "upstream_timeout" : "upstream_or_stream_error";
  }
  result.complete_ms ??= elapsed();
  if (!result.error && (!result.done_marker || result.first_content_ms === null || result.finish_reason === null)) {
    result.error = "incomplete_or_empty_stream";
  }
  return result;
}

export default {
  async fetch(request, env) {
    if (!await isAuthorized(request, env)) return json({ error: "not_found" }, 404);
    const path = new URL(request.url).pathname;
    const colo = request.cf?.colo ?? null;
    if (path === "/health" && request.method === "GET") return json({ colo });
    if (request.method !== "POST" || !Object.hasOwn(upstreams, path)) return json({ error: "not_found" }, 404);

    const authorization = request.headers.get("Authorization") ?? "";
    if (!/^Bearer [!-~]{1,512}$/.test(authorization)) return json({ error: "bad_request" }, 400);
    const contentLength = Number(request.headers.get("Content-Length"));
    if (!Number.isInteger(contentLength) || contentLength < 1 || contentLength > 8192) {
      return json({ error: "bad_request" }, 400);
    }
    const body = await request.text();
    const [url, model] = upstreams[path];
    let payload;
    try { payload = JSON.parse(body); } catch { return json({ error: "bad_request" }, 400); }
    const thinkingDisabled = path === "/deepseek"
      ? payload?.reasoning_effort === "none"
      : payload?.chat_template_kwargs?.thinking === false;
    if (!thinkingDisabled || payload.model !== model || payload.stream !== true || payload.max_tokens !== 128) {
      return json({ error: "bad_request" }, 400);
    }
    return json(await measure(url, authorization, body, colo));
  },
};
