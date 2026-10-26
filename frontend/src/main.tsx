import React, { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  NavLink,
  Route,
  Routes,
  useNavigate,
} from "react-router-dom";
import { AnswerMessage } from "./components/AnswerMessage";
import {
  Activity,
  ArrowDownToLine,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CloudUpload,
  FileText,
  FolderOpen,
  Layers,
  LoaderCircle,
  Menu,
  MessageSquare,
  Plus,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
  RotateCw,
  ExternalLink,
  PanelRightClose,
} from "lucide-react";
import {
  api,
  post,
  preview,
  pageImage,
  type Doc,
  type Source,
  type Chat,
  type Answer,
} from "./services/api";
import { redactDocument } from "./services/chatState";
import "./styles.css";

type Workspace = { id: string; name: string };
type Recent = { id: string; title: string };
function App() {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]),
    [workspace, setWorkspace] = useState("default");
  const [docs, setDocs] = useState<Doc[]>([]),
    [selected, setSelected] = useState<Doc | null>(null);
  const [messages, setMessages] = useState<Chat[]>([]),
    [conversation, setConversation] = useState<string | null>(null),
    [recent, setRecent] = useState<Recent[]>([]);
  const [question, setQuestion] = useState(""),
    [busy, setBusy] = useState(false),
    [uploading, setUploading] = useState(false),
    [error, setError] = useState(""),
    [online, setOnline] = useState(false);
  const [source, setSource] = useState<Source | null>(null),
    [page, setPage] = useState(1),
    [tab, setTab] = useState<"chat" | "sources">("chat"),
    [query, setQuery] = useState(""),
    [mobile, setMobile] = useState(false),
    [showWorkspace, setShowWorkspace] = useState(false),
    [workspaceName, setWorkspaceName] = useState("");
  const [health, setHealth] = useState<Record<string, string>>({}),
    [latency, setLatency] = useState<number | null>(null);
  const fileRef = useRef<HTMLInputElement>(null),
    bottom = useRef<HTMLDivElement>(null),
    navigate = useNavigate();
  const activeWorkspace = useRef(workspace);
  activeWorkspace.current = workspace;
  const refreshVersion = useRef(0);
  const chatVersion = useRef(0);
  const refresh = useCallback(async () => {
    const version = ++refreshVersion.current;
    try {
      const [d, c] = await Promise.all([
        api<Doc[]>(`/documents?workspace_id=${workspace}`),
        api<Recent[]>(`/conversations?workspace_id=${workspace}`),
      ]);
      if (
        activeWorkspace.current !== workspace ||
        version !== refreshVersion.current
      )
        return;
      setDocs(d);
      setRecent(c);
      setSelected((old) =>
        old ? (d.find((x) => x.id === old.id) ?? null) : null,
      );
      setOnline(true);
    } catch (e) {
      if (
        activeWorkspace.current !== workspace ||
        version !== refreshVersion.current
      )
        return;
      setOnline(false);
      setError((e as Error).message);
    }
  }, [workspace]);
  useEffect(() => {
    api<Workspace[]>("/workspaces")
      .then(setWorkspaces)
      .catch(() => setError("Backend is offline. Start FastAPI on port 8000."));
    api<Record<string, string>>("/health")
      .then(setHealth)
      .catch(() => {});
  }, []);
  useEffect(() => {
    setSelected(null);
    setMessages([]);
    setConversation(null);
    setSource(null);
    chatVersion.current++;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      await refresh();
      if (!stopped) timer = setTimeout(() => void poll(), 3000);
    }
    void poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [refresh]);
  useEffect(() => {
    const scroller = bottom.current?.parentElement;
    scroller?.scrollTo({ top: scroller.scrollHeight, behavior: "smooth" });
  }, [messages, busy]);
  function selectDoc(d: Doc, p = 1) {
    setSelected(d);
    setPage(p);
    navigate("/workspace");
  }
  async function upload(files: FileList | null) {
    if (!files || uploading) return;
    setUploading(true);
    setError("");
    try {
      for (const file of Array.from(files)) {
        const form = new FormData();
        form.append("file", file);
        form.append("workspace_id", workspace);
        const d = await api<Doc>("/documents/upload", {
          method: "POST",
          body: form,
        });
        setSelected(d);
      }
      navigate("/workspace");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      await refresh();
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }
  async function submit(e?: React.FormEvent, text?: string) {
    e?.preventDefault();
    const q = text ?? question;
    if (!q.trim() || busy) return;
    setBusy(true);
    setQuestion("");
    setError("");
    const optimistic: Chat = { role: "user", answer: q };
    setMessages((m) => [...m, optimistic]);
    try {
      const result = await api<Answer>(
        "/chat/ask",
        post({
          question: q,
          workspace_id: workspace,
          document_ids: selected ? [selected.id] : undefined,
          conversation_id: conversation,
        }),
      );
      setMessages((m) => [...m, { ...result, role: "assistant" }]);
      setConversation(result.conversation_id);
      setLatency(result.retrieval.latency_ms);
      await refresh();
    } catch (e) {
      setError((e as Error).message);
      setMessages((m) => m.filter((item) => item !== optimistic));
      setQuestion(q);
    } finally {
      setBusy(false);
    }
  }
  async function remove(d: Doc) {
    try {
      // Hide evidence immediately, including when physical cleanup needs a retry.
      setMessages((items) => redactDocument(items, d.id));
      setSource(null);
      await api(`/documents/${d.id}?workspace_id=${workspace}`, {
        method: "DELETE",
      });
      if (selected?.id === d.id) {
        setSelected(null);
        setSource(null);
      }
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function retry(d: Doc) {
    if (d.status === "deleting") return remove(d);
    try {
      await api(`/documents/${d.id}/reindex?workspace_id=${workspace}`, {
        method: "POST",
      });
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  function openSource(s: Source) {
    const d = docs.find((x) => x.id === s.document_id);
    if (d) {
      selectDoc(d, s.page);
      setSource(s);
      setTab("sources");
    } else setError("This source document has been deleted.");
  }
  async function loadChat(c: Recent) {
    if (busy) return;
    const version = ++chatVersion.current;
    try {
      const history = await api<Chat[]>(
        `/conversations/${c.id}?workspace_id=${workspace}`,
      );
      if (
        version !== chatVersion.current ||
        activeWorkspace.current !== workspace
      )
        return;
      setMessages(history);
      setConversation(c.id);
      setMobile(false);
      navigate("/workspace");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  const allSources = messages.flatMap((m) => m.citations ?? []),
    indexed = docs.filter((d) => d.status === "indexed");
  const empty = (
    <div
      className="empty-document"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        void upload(e.dataTransfer.files);
      }}
    >
      <div className="document-stack">
        <FileText size={46} />
        <span>
          <Sparkles size={16} />
        </span>
      </div>
      <span className="eyebrow">YOUR KNOWLEDGE, CONNECTED</span>
      <h2>
        Every document.
        <br />A new conversation.
      </h2>
      <p>
        Turn your PDFs into answers you can trace.
        <br />
        Upload a document to start exploring.
      </p>
      <button
        className="primary"
        onClick={() => fileRef.current?.click()}
        disabled={uploading}
      >
        <CloudUpload size={17} />
        {uploading ? "Uploading…" : "Upload your first PDF"}
        <ArrowRight size={16} />
      </button>
      <small>PDF files up to 20 MB · Text-based documents</small>
      <div className="empty-benefits">
        <span>
          <ShieldCheck size={15} />
          Page-level citations
        </span>
        <span>
          <Layers size={15} />
          Multiple documents
        </span>
      </div>
    </div>
  );
  const workspaceView = (
    <>
      <div className="section-heading">
        <div>
          <span className="eyebrow">DOCUMENT WORKSPACE</span>
          <h1>
            {selected ? "Document explorer" : "Your knowledge workspace"}
            <span className="pill">{docs.length} documents</span>
          </h1>
          <p>
            {selected
              ? "Read the original. Ask better questions. Follow the evidence."
              : "A clearer view of everything you know."}
          </p>
        </div>
        <button
          className="primary"
          onClick={() => fileRef.current?.click()}
          disabled={uploading}
        >
          <Plus size={16} />
          {uploading ? "Uploading…" : "Upload PDF"}
        </button>
      </div>
      <div className="workbench">
        <section className="document-column">
          <div className="panel viewer-panel">
            <div className="panel-title">
              <div className="file-label">
                <span className="file-icon">
                  <FileText size={18} />
                </span>
                <div>
                  <strong>{selected?.filename ?? "Document preview"}</strong>
                  <small>
                    {selected
                      ? `Added ${new Date(selected.created_at).toLocaleDateString()} · PDF document`
                      : "Select a document to explore its contents"}
                  </small>
                </div>
              </div>
              {selected && (
                <span className={`status ${selected.status}`}>
                  {selected.status === "indexed" && <Check size={12} />}{" "}
                  {selected.status}
                </span>
              )}
            </div>
            <div className="viewer-toolbar">
              <span>
                {selected
                  ? `Page ${page} of ${selected.pages || "—"}`
                  : "No document selected"}
              </span>
              <div>
                <button
                  aria-label="Previous page"
                  disabled={!selected || page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                >
                  <ChevronLeft size={16} />
                </button>
                <button
                  aria-label="Next page"
                  disabled={!selected || page >= selected.pages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  <ChevronRight size={16} />
                </button>
                <i />
                {selected && (
                  <a
                    title="Open PDF in new tab"
                    href={preview(selected.id, workspace, page)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <ExternalLink size={15} />
                  </a>
                )}
              </div>
            </div>
            <div className="pdf-stage">
              {selected ? (
                <img
                  key={`${selected.id}-${page}`}
                  alt={`${selected.filename}, page ${page}`}
                  src={pageImage(selected.id, workspace, page)}
                  onError={() =>
                    setError(
                      "Unable to render this page. Check the backend or open the original PDF in a new tab.",
                    )
                  }
                />
              ) : (
                empty
              )}
            </div>
            <div className="viewer-footer">
              <span>
                <ShieldCheck size={13} />
                Original document
              </span>
              <span>
                {selected
                  ? `${selected.pages} pages · ${(selected.size / 1024).toFixed(0)} KB`
                  : "Your next insight starts here"}
              </span>
            </div>
          </div>
          <div className="panel metadata">
            <div className="mini-title">
              Document metadata <ChevronDown size={14} />
            </div>
            <div className="metadata-grid">
              {[
                [
                  "File size",
                  selected ? `${(selected.size / 1024).toFixed(1)} KB` : "—",
                ],
                ["Format", "PDF"],
                ["Pages", selected?.pages ?? "—"],
                ["Index status", selected?.status ?? "Waiting"],
              ].map(([k, v]) => (
                <div key={k}>
                  <small>{k}</small>
                  <strong className={k === "Index status" ? "teal" : ""}>
                    {v}
                  </strong>
                </div>
              ))}
            </div>
            {selected?.warning && <p className="notice">{selected.warning}</p>}
            {selected?.error && (
              <p className="notice">
                {selected.error}
                <button onClick={() => void retry(selected)}>
                  {selected.status === "deleting"
                    ? "Retry deletion"
                    : "Retry indexing"}
                </button>
              </p>
            )}
          </div>
          <div className="panel processing">
            <div className="mini-title">
              <span>
                <Activity size={15} /> Processing overview
              </span>
              <span className="live-dot">Live</span>
            </div>
            <div className="stats-grid">
              <div>
                <small>Documents indexed</small>
                <strong>
                  {indexed.length}
                  <em> / {docs.length}</em>
                </strong>
                <div className="bars">
                  {Array.from({ length: 12 }, (_, i) => (
                    <b
                      key={i}
                      style={{
                        height: `${20 + ((i * 17) % 37)}px`,
                        opacity: docs.length ? 1 : 0.25,
                      }}
                    />
                  ))}
                </div>
              </div>
              <div>
                <small>Knowledge chunks</small>
                <strong>
                  {docs.reduce((n, d) => n + d.chunks, 0)}
                  <em> passages</em>
                </strong>
                <svg viewBox="0 0 160 45" aria-hidden="true">
                  <path d="M0 40 Q15 10 30 25 T60 20 T90 22 T120 16 T160 8" />
                </svg>
              </div>
              <div>
                <small>Processing status</small>
                <strong className="teal">
                  {docs.some((d) =>
                    ["uploaded", "processing"].includes(d.status),
                  )
                    ? "Processing"
                    : "Ready"}
                </strong>
                <div className="progress-track">
                  <span style={{ width: `${selected?.progress ?? 0}%` }} />
                </div>
                <small>
                  {selected
                    ? `${selected.progress}% complete`
                    : "Waiting for documents"}
                </small>
              </div>
            </div>
          </div>
        </section>
        <aside className="panel intelligence">
          <div className="intel-header">
            <div>
              <span className="spark-icon">
                <Sparkles size={17} />
              </span>
              <strong>Document intelligence</strong>
            </div>
            <PanelRightClose size={16} />
          </div>
          <div className="intel-tabs">
            <button
              className={tab === "chat" ? "active" : ""}
              onClick={() => setTab("chat")}
            >
              <MessageSquare size={14} />
              Conversation
            </button>
            <button
              className={tab === "sources" ? "active" : ""}
              onClick={() => setTab("sources")}
            >
              <BookOpen size={14} />
              Sources <span>{allSources.length}</span>
            </button>
          </div>
          {tab === "chat" ? (
            <>
              <div className="chat-scroll">
                {messages.length === 0 ? (
                  <div className="chat-welcome">
                    <div className="assistant-orb">
                      <Sparkles size={27} />
                    </div>
                    <h3>
                      Meet your documents.
                      <br />
                      Again.
                    </h3>
                    <p>
                      Ask a question. Uncover connections.
                      <br />
                      Get answers with evidence.
                    </p>
                    <div className="suggestions">
                      {[
                        "Summarize the key takeaways",
                        "What are the main recommendations?",
                        "Which risks are mentioned?",
                      ].map((q, i) => (
                        <button key={q} onClick={() => setQuestion(q)}>
                          <span>
                            {
                              [
                                <FileText size={15} />,
                                <Sparkles size={15} />,
                                <ShieldCheck size={15} />,
                              ][i]
                            }
                            {q}
                          </span>
                          <ArrowRight size={14} />
                        </button>
                      ))}
                    </div>
                    <span className="grounded">
                      <ShieldCheck size={13} />
                      Grounded in your documents
                    </span>
                  </div>
                ) : (
                  messages.map((m, i) => (
                    <AnswerMessage key={i} message={m} onSource={openSource} />
                  ))
                )}
                {busy && (
                  <div className="thinking">
                    <LoaderCircle size={16} className="spin" />
                    Retrieving evidence and generating an answer…
                  </div>
                )}
                <div ref={bottom} />
              </div>
              <div className="composer-wrap">
                <div className="chat-scope">
                  <span className="live-dot" />
                  {selected ? "Asking this document" : "Asking all documents"}
                  {latency !== null && (
                    <small>{(latency / 1000).toFixed(1)}s</small>
                  )}
                </div>
                <form className="composer" onSubmit={(e) => void submit(e)}>
                  <textarea
                    aria-label="Ask about your documents"
                    placeholder="Ask anything about your documents…"
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        void submit();
                      }
                    }}
                    rows={2}
                    maxLength={4000}
                  />
                  <div>
                    <span>
                      <ShieldCheck size={13} />
                      Evidence comes first
                    </span>
                    <button
                      className="send"
                      aria-label="Send question"
                      disabled={busy || !question.trim()}
                    >
                      {busy ? (
                        <LoaderCircle className="spin" size={16} />
                      ) : (
                        <ArrowRight size={18} />
                      )}
                    </button>
                  </div>
                </form>
                <small className="composer-note">
                  AI can make mistakes. Always check the sources.
                </small>
              </div>
            </>
          ) : (
            <div className="source-scroll">
              {source && (
                <div className="evidence">
                  <div className="eyebrow">
                    SELECTED EVIDENCE · {source.source_id}
                  </div>
                  <h3>{source.filename}</h3>
                  <span className="pill">Page {source.page}</span>
                  <blockquote>{source.text}</blockquote>
                  <small>
                    Retrieval similarity: {source.similarity.toFixed(3)}
                    <br />
                    Similarity is not factual certainty.
                  </small>
                </div>
              )}
              {allSources.length ? (
                allSources.map((s, i) => (
                  <button
                    className="source-card"
                    key={i}
                    onClick={() => openSource(s)}
                  >
                    <span>
                      <FileText size={16} />
                      {s.filename}
                    </span>
                    <small>
                      Page {s.page} · {s.source_id}
                    </small>
                    <p>{s.text.slice(0, 180)}…</p>
                  </button>
                ))
              ) : (
                <div className="sources-empty">
                  <BookOpen size={30} />
                  <h3>Evidence lives here</h3>
                  <p>
                    Sources appear after you ask a question with sufficient
                    document evidence.
                  </p>
                </div>
              )}
            </div>
          )}
        </aside>
      </div>
    </>
  );
  return (
    <div className="app">
      <input
        hidden
        ref={fileRef}
        type="file"
        accept="application/pdf,.pdf"
        multiple
        onChange={(e) => void upload(e.target.files)}
      />
      {mobile && (
        <div className="mobile-scrim" onClick={() => setMobile(false)} />
      )}
      <aside className={`sidebar ${mobile ? "open" : ""}`}>
        <a className="brand" href="/">
          <div className="brand-mark">
            <Layers size={23} />
          </div>
          DocPilot<span>AI</span>
        </a>
        <div className="workspace-picker">
          <span className="workspace-avatar">P</span>
          <div>
            <small>WORKSPACE</small>
            <select
              disabled={busy || uploading}
              aria-label="Select workspace"
              value={workspace}
              onChange={(e) => setWorkspace(e.target.value)}
            >
              {workspaces.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
          </div>
          <ChevronDown size={14} />
        </div>
        <nav>
          <NavLink to="/" end>
            <Layers size={18} />
            Overview
          </NavLink>
          <NavLink to="/workspace">
            <FolderOpen size={18} />
            Document workspace<span>{docs.length}</span>
          </NavLink>
          <NavLink to="/documents">
            <FileText size={18} />
            My documents
          </NavLink>
          <NavLink to="/settings">
            <Settings size={18} />
            Settings
          </NavLink>
        </nav>
        <div className="sidebar-rule" />
        <div className="side-label">
          YOUR DOCUMENTS
          <button title="Upload PDF" onClick={() => fileRef.current?.click()}>
            <Plus size={15} />
          </button>
        </div>
        <div className="side-documents">
          {docs.length ? (
            docs.slice(0, 8).map((d) => (
              <button
                key={d.id}
                className={selected?.id === d.id ? "selected" : ""}
                onClick={() => selectDoc(d)}
              >
                <FileText size={15} />
                <span>{d.filename}</span>
                <i className={d.status === "indexed" ? "indexed-dot" : ""} />
              </button>
            ))
          ) : (
            <p>
              Upload a PDF to build
              <br />
              your knowledge collection.
            </p>
          )}
        </div>
        <button
          disabled={busy}
          className="new-chat"
          onClick={() => {
            chatVersion.current++;
            setMessages([]);
            setConversation(null);
            setSource(null);
            setTab("chat");
            navigate("/workspace");
          }}
        >
          <Plus size={16} />
          New conversation
        </button>
        <div className="side-label">RECENT CONVERSATIONS</div>
        <div className="recent-chats">
          {recent
            .slice(-4)
            .reverse()
            .map((c) => (
              <button key={c.id} onClick={() => void loadChat(c)}>
                <MessageSquare size={14} />
                <span>{c.title}</span>
              </button>
            ))}
        </div>
        <div className="sidebar-bottom">
          <div className="local-info">
            <ShieldCheck size={18} />
            <div>
              <strong>Your local workspace</strong>
              <small>Stored on this device</small>
            </div>
          </div>
          <button className="profile" onClick={() => navigate("/settings")}>
            <span className="avatar">YO</span>
            <div>
              <strong>Local operator</strong>
              <small>Personal account</small>
            </div>
            <Settings size={15} />
          </button>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div>
            <button
              className="mobile-menu"
              aria-label="Open navigation"
              onClick={() => setMobile(true)}
            >
              <Menu size={20} />
            </button>
            <span className="breadcrumb">Workspace</span>
            <ChevronRight size={13} />
            <strong>
              {workspaces.find((w) => w.id === workspace)?.name ??
                "Personal workspace"}
            </strong>
          </div>
          <div>
            <span className={`connection ${online ? "connected" : ""}`}>
              <i />
              {online ? "System connected" : "Backend offline"}
            </span>
            <button
              className="icon-button"
              title="Search documents"
              onClick={() => navigate("/documents")}
            >
              <Search size={18} />
            </button>
            <span className="top-avatar">YO</span>
          </div>
        </header>
        <main>
          {error && (
            <div className="error" role="alert">
              {error}
              <button aria-label="Dismiss error" onClick={() => setError("")}>
                <X size={16} />
              </button>
            </div>
          )}
          <Routes>
            <Route
              path="/"
              element={
                <>
                  <div className="section-heading">
                    <div>
                      <span className="eyebrow">
                        A LITTLE CLARITY GOES A LONG WAY
                      </span>
                      <h1>Your documents. Clearer thinking.</h1>
                      <p>
                        Explore, understand, and connect the knowledge in your
                        PDFs.
                      </p>
                    </div>
                    <span className="pill">
                      <Sparkles size={13} />
                      Document intelligence
                    </span>
                  </div>
                  <section className="welcome-hero">
                    <div>
                      <span className="eyebrow">
                        FROM INFORMATION TO UNDERSTANDING
                      </span>
                      <h2>
                        The answer is in there.
                        <br />
                        <span>Let’s find it.</span>
                      </h2>
                      <p>
                        A thoughtful assistant for your document collection.
                        <br />
                        Ask naturally. Get grounded answers. See every source.
                      </p>
                      <button
                        className="primary"
                        onClick={() => fileRef.current?.click()}
                      >
                        <CloudUpload size={17} />
                        Upload a document
                        <ArrowRight size={17} />
                      </button>
                      <button
                        className="text-button"
                        onClick={() => navigate("/workspace")}
                      >
                        Open workspace
                        <ArrowRight size={15} />
                      </button>
                    </div>
                    <div className="hero-art">
                      <div className="art-sheet">
                        <div className="art-file">
                          <FileText size={25} />
                          <span>YOUR NEXT DISCOVERY</span>
                          <Check size={15} />
                        </div>
                        <i />
                        <i />
                        <i />
                        <div className="art-chart">
                          {[28, 47, 38, 65, 58, 86, 96].map((h, i) => (
                            <b key={i} style={{ height: h }} />
                          ))}
                        </div>
                        <i />
                        <i />
                      </div>
                      <div className="art-answer">
                        <Sparkles size={19} />
                        <div>
                          Clarity, with a source.
                          <small>
                            Every insight leads back to the evidence.
                          </small>
                        </div>
                        <ShieldCheck size={18} />
                      </div>
                    </div>
                  </section>
                  <div className="overview-stats">
                    {[
                      [FileText, "Documents", docs.length],
                      [
                        Layers,
                        "Indexed passages",
                        docs.reduce((n, d) => n + d.chunks, 0),
                      ],
                      [MessageSquare, "Conversations", recent.length],
                    ].map(([Icon, label, value]) => {
                      const I = Icon as typeof FileText;
                      return (
                        <div
                          className="panel overview-stat"
                          key={String(label)}
                        >
                          <I size={22} />
                          <div>
                            <small>{String(label)}</small>
                            <strong>{String(value)}</strong>
                          </div>
                          <ArrowRight size={16} />
                        </div>
                      );
                    })}
                  </div>
                  <div className="section-heading compact">
                    <div>
                      <h2>Recent documents</h2>
                      <p>Your knowledge, ready to explore.</p>
                    </div>
                    <button
                      className="text-button"
                      onClick={() => navigate("/documents")}
                    >
                      View all
                      <ArrowRight size={15} />
                    </button>
                  </div>
                  {docs.length ? (
                    <div className="document-cards">
                      {docs.slice(0, 3).map((d) => (
                        <button
                          className="panel document-card"
                          key={d.id}
                          onClick={() => selectDoc(d)}
                        >
                          <span className="file-icon">
                            <FileText size={23} />
                          </span>
                          <h3>{d.filename}</h3>
                          <p>
                            {d.pages} pages · {(d.size / 1024).toFixed(0)} KB
                          </p>
                          <span className={`status ${d.status}`}>
                            {d.status}
                          </span>
                        </button>
                      ))}
                    </div>
                  ) : (
                    <div className="panel empty-row">
                      <FolderOpen size={25} />
                      <div>
                        <strong>A fresh start for your knowledge</strong>
                        <p>Add your first PDF. We’ll take care of the rest.</p>
                      </div>
                      <button
                        className="secondary"
                        onClick={() => fileRef.current?.click()}
                      >
                        <Plus size={15} />
                        Add document
                      </button>
                    </div>
                  )}
                  <div className="privacy-note">
                    <ShieldCheck size={15} />
                    PDFs and indexes are stored locally. Your configured LLM may
                    send excerpts to an external provider.
                  </div>
                </>
              }
            />
            <Route path="/workspace" element={workspaceView} />
            <Route
              path="/documents"
              element={
                <>
                  <div className="section-heading">
                    <div>
                      <span className="eyebrow">YOUR KNOWLEDGE LIBRARY</span>
                      <h1>
                        My documents <span className="pill">{docs.length}</span>
                      </h1>
                      <p>Manage the sources behind your answers.</p>
                    </div>
                    <button
                      className="primary"
                      onClick={() => fileRef.current?.click()}
                    >
                      <Plus size={16} />
                      Upload PDFs
                    </button>
                  </div>
                  <div className="library-search">
                    <Search size={17} />
                    <input
                      aria-label="Search documents"
                      placeholder="Search by filename…"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                    />
                  </div>
                  <div className="panel library">
                    {docs.length
                      ? docs
                          .filter((d) =>
                            d.filename
                              .toLowerCase()
                              .includes(query.toLowerCase()),
                          )
                          .map((d) => (
                            <div className="library-row" key={d.id}>
                              <button
                                className="library-file"
                                onClick={() => selectDoc(d)}
                              >
                                <span className="file-icon">
                                  <FileText size={20} />
                                </span>
                                <div>
                                  <strong>{d.filename}</strong>
                                  <small>
                                    {d.pages} pages ·{" "}
                                    {(d.size / 1024).toFixed(0)} KB · {d.chunks}{" "}
                                    chunks
                                  </small>
                                  {d.error && (
                                    <small className="failure-text">
                                      {d.error}
                                    </small>
                                  )}
                                </div>
                              </button>
                              <span className={`status ${d.status}`}>
                                {d.status}
                              </span>
                              <button
                                className="icon-button"
                                title={
                                  d.status === "deleting"
                                    ? "Retry deletion"
                                    : "Reindex document"
                                }
                                onClick={() => void retry(d)}
                              >
                                <RotateCw size={16} />
                              </button>
                              <a
                                className="icon-button"
                                title="Download original PDF"
                                href={preview(d.id, workspace)}
                                target="_blank"
                                rel="noreferrer"
                              >
                                <ArrowDownToLine size={16} />
                              </a>
                              <button
                                className="icon-button danger"
                                title="Delete document and index"
                                onClick={() => void remove(d)}
                              >
                                <Trash2 size={16} />
                              </button>
                            </div>
                          ))
                      : empty}
                  </div>
                </>
              }
            />
            <Route
              path="/settings"
              element={
                <>
                  <div className="section-heading">
                    <div>
                      <span className="eyebrow">MAKE YOURSELF AT HOME</span>
                      <h1>Settings & configuration</h1>
                      <p>
                        A transparent view of how your documents are processed.
                      </p>
                    </div>
                  </div>
                  <section className="panel settings-panel">
                    <h2>
                      <Settings size={19} />
                      Model configuration
                    </h2>
                    <p>
                      Configure these values in <code>backend/.env</code> and
                      restart the backend. Secrets stay on the server.
                    </p>
                    {[
                      [
                        "Embedding model",
                        health.embedding_model ?? "Not connected",
                      ],
                      ["LLM provider", health.llm_provider ?? "Not connected"],
                      ["LLM model", health.llm_model ?? "Not connected"],
                      [
                        "Deployment",
                        "Single-user local · no multi-user authentication",
                      ],
                    ].map(([k, v]) => (
                      <div className="setting-row" key={k}>
                        <span>{k}</span>
                        <code>{v}</code>
                      </div>
                    ))}
                    <div className="config-help">
                      <ShieldCheck size={21} />
                      <p>
                        Ollama runs answers on your machine without a paid API
                        key. An external provider receives retrieved excerpts.
                        PDF files, embeddings, and conversations are stored on
                        disk until explicitly deleted. Conversation snapshots
                        may retain evidence after a document is deleted.
                      </p>
                    </div>
                  </section>
                  <section className="panel settings-panel">
                    <h2>
                      <Layers size={19} />
                      Workspaces
                    </h2>
                    <p>Separate document collections for different projects.</p>
                    <button
                      className="secondary"
                      onClick={() => setShowWorkspace(true)}
                    >
                      <Plus size={15} />
                      Create workspace
                    </button>
                    <a
                      className="text-button"
                      href="http://127.0.0.1:8000/docs"
                      target="_blank"
                      rel="noreferrer"
                    >
                      API documentation
                      <ExternalLink size={14} />
                    </a>
                  </section>
                </>
              }
            />
            <Route
              path="*"
              element={
                <div className="not-found">
                  <h1>Page not found</h1>
                  <p>Let’s get you back to your documents.</p>
                  <button className="primary" onClick={() => navigate("/")}>
                    <ArrowLeft size={16} />
                    Back to overview
                  </button>
                </div>
              }
            />
          </Routes>
        </main>
        <footer className="app-footer">
          <span>
            DOCPILOT <b>AI</b>
          </span>
          <span>Less searching. More understanding.</span>
          <span>
            <ShieldCheck size={12} />
            Evidence-grounded intelligence
          </span>
        </footer>
      </div>
      {showWorkspace && (
        <div className="modal-overlay">
          <form
            className="panel modal"
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                const w = await api<Workspace>(
                  "/workspaces",
                  post({ name: workspaceName }),
                );
                setWorkspaces((ws) => [...ws, w]);
                setWorkspace(w.id);
                setShowWorkspace(false);
                setWorkspaceName("");
              } catch (e) {
                setError((e as Error).message);
              }
            }}
          >
            <button
              type="button"
              className="modal-close"
              aria-label="Close"
              onClick={() => setShowWorkspace(false)}
            >
              <X size={18} />
            </button>
            <h2>A space for your next project</h2>
            <label>
              Workspace name
              <input
                value={workspaceName}
                onChange={(e) => setWorkspaceName(e.target.value)}
                required
                maxLength={80}
              />
            </label>
            <button className="primary">
              Create workspace
              <ArrowRight size={16} />
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <BrowserRouter>
    <App />
  </BrowserRouter>,
);
