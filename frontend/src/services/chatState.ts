import type { Chat } from "./api";

export function redactDocument(messages: Chat[], documentId: string): Chat[] {
  return messages.map((message) =>
    message.role === "assistant" &&
    [...(message.sources ?? []), ...(message.citations ?? [])].some(
      (s) => s.document_id === documentId,
    )
      ? {
          role: "assistant",
          answer:
            "This answer was removed because a source document was deleted.",
          sources: [],
          citations: [],
          insufficient_evidence: true,
        }
      : message,
  );
}
