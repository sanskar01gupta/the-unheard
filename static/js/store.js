const KEY = "unheard.v1";
const LOCK_KEY = "unheard.lock.v1";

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

export function loadLock() {
  try {
    const raw = localStorage.getItem(LOCK_KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    return {
      enabled: Boolean(parsed.enabled && parsed.hash),
      hash: typeof parsed.hash === "string" ? parsed.hash : "",
    };
  } catch {
    return { enabled: false, hash: "" };
  }
}

export function saveLock(lock) {
  try {
    localStorage.setItem(
      LOCK_KEY,
      JSON.stringify({
        enabled: Boolean(lock.enabled && lock.hash),
        hash: lock.hash || "",
      })
    );
  } catch {
    /* storage blocked: lock stays for this session only */
  }
}

export function clearLock() {
  try {
    localStorage.removeItem(LOCK_KEY);
  } catch {
    /* ignore */
  }
}
