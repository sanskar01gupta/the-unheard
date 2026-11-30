async function post(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json();
}

export function respond({ text, profile, history, turn }) {
  return post("/api/respond", { text, profile, history, turn });
}

export function reflect({ profile, history }) {
  return post("/api/reflect", { profile, history });
}

export async function health() {
  const response = await fetch("/api/health");
  return response.json();
}
