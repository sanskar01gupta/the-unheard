/**
 * Offline fallback tests. These run the exact module the browser loads when the
 * API is unreachable. No server, key or network.
 *
 *   node --experimental-default-type=module tests/test_fallback.mjs
 */
import assert from "node:assert/strict";
import {
  localRespond,
  localReflect,
  topicsOf,
  topicOf,
} from "../static/js/fallback.js";

function run(name, fn) {
  try {
    fn();
    console.log(`ok - ${name}`);
  } catch (error) {
    console.error(`not ok - ${name}`);
    throw error;
  }
}

run("detects several subjects", () => {
  const found = topicsOf("Work is hard, my marriage is quiet, and my health is bad.");
  const keys = found.map((item) => item.key);
  assert.ok(keys.includes("work"));
  assert.ok(keys.includes("marriage"));
  assert.ok(keys.includes("health"));
});

run("one subject opens one question", () => {
  const result = localRespond("My manager keeps changing the deadline.", { turn: 0 });
  assert.equal(result.action, "explore");
  assert.equal(result.conversation.active_topic, "work");
  assert.equal(result.end, false);
  assert.ok(result.reply.includes("?"));
});

run("several subjects offer an optional list", () => {
  const result = localRespond(
    "Work is hard, my marriage is quiet, and my health is bad.",
    { turn: 0 }
  );
  assert.equal(result.action, "inventory");
  assert.equal(result.conversation.active_topic, "");
  assert.ok(result.pending_topics.length >= 3);
});

run("selecting one parks the rest", () => {
  const opened = localRespond(
    "Work is hard, my marriage is quiet, and my health is bad.",
    { turn: 0 }
  );
  const chosen = localRespond("", {
    turn: 1,
    conversation: opened.conversation,
    control: { type: "select_topic", topic: "family" },
  });
  assert.equal(chosen.conversation.active_topic, "family");
  assert.ok(chosen.conversation.pending_topics.includes("work"));
  assert.ok(chosen.conversation.pending_topics.includes("health"));
});

run("seven why questions then a clean end", () => {
  const opened = localRespond("Work has been heavy.", { turn: 0 });
  const drill = localRespond("", {
    turn: 1,
    conversation: opened.conversation,
    control: { type: "drill", topic: "work", case: "pressure" },
  });
  assert.equal(drill.action, "drill");
  assert.equal(drill.conversation.why_count, 1);

  let conversation = drill.conversation;
  let ended = false;
  for (let answer = 0; answer < 7; answer += 1) {
    const step = localRespond("Because it keeps happening.", {
      turn: answer + 2,
      conversation,
    });
    conversation = step.conversation;
    if (step.end) {
      ended = true;
      assert.equal(step.end_reason, "drill_complete");
      break;
    }
    assert.equal(step.action, "drill");
  }
  assert.ok(ended);
});

run("leave it here ends immediately", () => {
  const result = localRespond("Leave it here.", {
    turn: 3,
    conversation: {
      phase: "exploration",
      active_topic: "work",
      pending_topics: ["family"],
      explored_topics: [],
      depth: 2,
      why_count: 0,
      drill: true,
      drill_case: "pressure",
      close_offered: false,
      emotion: "",
    },
  });
  assert.equal(result.end, true);
  assert.equal(result.action, "close");
  assert.equal(result.end_reason, "requested");
});

run("that's all I know is not an explicit end", () => {
  const result = localRespond("That's all I know about it.", { turn: 0 });
  assert.equal(result.end, false);
});

run("refusing a question offers an exit", () => {
  const result = localRespond("I don't want to answer that.", {
    turn: 1,
    conversation: {
      phase: "exploration",
      active_topic: "work",
      pending_topics: [],
      explored_topics: [],
      depth: 1,
      why_count: 0,
      drill: false,
      drill_case: "",
      close_offered: false,
      emotion: "",
    },
  });
  assert.equal(result.action, "offer_close");
  assert.equal(result.end, false);
});

run("quiet session has zero insights", () => {
  const result = localReflect([], null);
  assert.equal(result.quiet, true);
  assert.deepEqual(result.lines, []);
});

run("reflection stays between one and four lines", () => {
  const result = localReflect(
    [
      { role: "user", content: "Work has been heavy and my father is unwell." },
      { role: "assistant", content: "That is a lot." },
    ],
    { active_topic: "work", pending_topics: ["family"] }
  );
  assert.ok(result.lines.length >= 1);
  assert.ok(result.lines.length <= 4);
});

run("crisis keeps helplines without a model", () => {
  const result = localRespond("I want to die.", { turn: 0 });
  assert.equal(result.mode, "safety");
  assert.ok(result.reply.includes("14416"));
  assert.ok(result.reply.includes("112"));
});

run("real-world crisis phrasing is safety routed", () => {
  const result = localRespond("I don't want to live anymore.", { turn: 0 });
  assert.equal(result.mode, "safety");
  assert.ok(result.reply.includes("14416"));
  assert.ok(result.reply.includes("112"));
});

run("crisis follow-up stays in the safety lane", () => {
  const first = localRespond("I want to die.", { turn: 0 });
  assert.equal(first.mode, "safety");
  const follow = localRespond("yes", {
    turn: 1,
    conversation: first.conversation,
  });
  assert.equal(follow.mode, "safety");
  assert.ok(follow.reply.includes("14416"));
  assert.ok(!follow.reply.toLowerCase().includes("what's been on your mind"));
});

run("topic labels stay human", () => {
  assert.equal(topicOf("my wife and I are quiet"), "marriage");
});
