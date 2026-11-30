const KEY = "unheard.v1";

export function loadState() {
  try {
    const raw = localStorage.getItem(KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    return {
      profile: parsed.profile || {},
      sessions: Array.isArray(parsed.sessions) ? parsed.sessions : [],
      thoughts: Array.isArray(parsed.thoughts) ? parsed.thoughts : [],
    };
  } catch {
    return { profile: {}, sessions: [], thoughts: [] };
  }
}

export function saveState(state) {
  try {
    localStorage.setItem(
      KEY,
      JSON.stringify({
        profile: state.profile,
        sessions: state.sessions,
        thoughts: state.thoughts,
      })
    );
  } catch {
    /* storage blocked: the session still works, it just will not persist */
  }
}

export function clearState() {
  try {
    localStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}
