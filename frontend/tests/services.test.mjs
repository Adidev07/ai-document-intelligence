import test from "node:test";
import assert from "node:assert/strict";
import { api } from "../src/services/api.ts";
import { redactDocument } from "../src/services/chatState.ts";

test("empty successful response is accepted", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response(null, { status: 204 });
    assert.equal(await api("/empty"), undefined);
  } finally {
    globalThis.fetch = original;
  }
});

test("validation errors display messages without echoing submitted secrets", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async () =>
      new Response(
        JSON.stringify({
          detail: [{ msg: "Question too long", input: "SECRET" }],
        }),
        { status: 422 },
      );
    await assert.rejects(api("/ask"), { message: "Question too long" });
  } finally {
    globalThis.fetch = original;
  }
});

test("abort remains an abort rather than an offline error", async () => {
  const original = globalThis.fetch;
  try {
    globalThis.fetch = async () => {
      throw new DOMException("Cancelled", "AbortError");
    };
    await assert.rejects(api("/ask"), { name: "AbortError" });
  } finally {
    globalThis.fetch = original;
  }
});

test("deletion removes assistant evidence but preserves unrelated messages", () => {
  const user = { role: "user", answer: "Budget?" };
  const unrelated = {
    role: "assistant",
    answer: "Other",
    sources: [{ document_id: "other" }],
  };
  const result = redactDocument(
    [
      user,
      {
        role: "assistant",
        answer: "SECRET",
        citations: [{ document_id: "removed" }],
      },
      unrelated,
    ],
    "removed",
  );
  assert.equal(result[0], user);
  assert.equal(result[2], unrelated);
  assert.equal(JSON.stringify(result).includes("SECRET"), false);
  assert.deepEqual(result[1].citations, []);
});
