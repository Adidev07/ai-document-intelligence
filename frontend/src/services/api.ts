export type Doc = {
  id: string;
  filename: string;
  status: string;
  error: string | null;
  warning: string | null;
  pages: number;
  chunks: number;
  size: number;
  progress: number;
  created_at: string;
};
export type Source = {
  source_id: string;
  document_id: string;
  filename: string;
  page: number;
  chunk_id: string;
  text: string;
  similarity: number;
};
export type Chat = {
  role: "user" | "assistant";
  answer: string;
  citations?: Source[];
  sources?: Source[];
  insufficient_evidence?: boolean;
};
export type Answer = Chat & {
  conversation_id: string;
  retrieval: { latency_ms: number };
};
export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch("/api/v1" + path, options);
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") throw error;
    throw new Error(
      "Backend is offline. Start FastAPI on port 8000 and try again.",
    );
  }
  const body = await response.text();
  if (response.ok && !body.trim()) return undefined as T;
  let data;
  try {
    data = JSON.parse(body);
  } catch {
    throw new Error(
      "Backend is unavailable. Start FastAPI on port 8000 and try again.",
    );
  }
  if (!response.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : Array.isArray(data.detail)
          ? data.detail
              .map((item: { msg?: string }) => item.msg ?? "Invalid input")
              .join("; ")
          : "Request failed. Check the input and try again.",
    );
  return data as T;
}
export const post = (data: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});
export const preview = (id: string, workspace: string, page = 1) =>
  `/api/v1/documents/${id}/preview?workspace_id=${encodeURIComponent(workspace)}#page=${page}`;

export const pageImage = (id: string, workspace: string, page: number) =>
  `/api/v1/documents/${id}/pages/${page}?workspace_id=${encodeURIComponent(workspace)}`;
