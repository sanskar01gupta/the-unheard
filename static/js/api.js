const TIMEOUT_MS = 15000;

async function post(path, body, { signal } = {}) {
  let lastError = null;

  for (let attempt = 0; attempt < 2; attempt += 1) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
    const forwardAbort = () => {
      try { controller.abort(); } catch { /* ignore */ }
    };
    if (signal) {
      if (signal.aborted) forwardAbort();
      else signal.addEventListener("abort", forwardAbort, { once: true });
    }

    try {
      const response = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: controller.signal,
      });

      if (response.ok) return response.json();

      lastError = new Error(`Request failed (${response.status})`);
      // These will not improve on a retry: protected preview, bad route, etc.
      if ([400, 401, 403, 404, 422].includes(response.status)) break;
    } catch (error) {
      lastError = error;
      // A cancelled request is intentional. Do not retry it.
      if (signal && signal.aborted) break;
    } finally {
      clearTimeout(timer);
      if (signal && typeof signal.removeEventListener === "function") {
        signal.removeEventListener("abort", forwardAbort);
      }
    }

    if (attempt === 0) {
      await new Promise((resolve) => setTimeout(resolve, 600));
    }
  }

  throw lastError || new Error("Request failed");
}

export function respond({ text, profile, history, turn, conversation, control, signal }) {
  return post(
    "/api/respond",
    { text, profile, history, turn, conversation, control },
    { signal }
  );
}

export function reflect({ profile, history, conversation, signal }) {
  return post("/api/reflect", { profile, history, conversation }, { signal });
}

export async function health() {
  const response = await fetch("/api/health");
  return response.json();
}
