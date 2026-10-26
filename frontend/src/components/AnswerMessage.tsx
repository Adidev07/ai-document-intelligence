import { Children, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import { ArrowRight, FileText, Sparkles } from "lucide-react";
import type { Chat, Source } from "../services/api";

export function AnswerMessage({
  message,
  onSource,
}: {
  message: Chat;
  onSource: (source: Source) => void;
}) {
  function citations(children: ReactNode): ReactNode {
    return Children.map(children, (child) =>
      typeof child === "string"
        ? child.split(/(\[S\d+\])/).map((part, index) => {
            const source = message.citations?.find(
              (item) => `[${item.source_id}]` === part,
            );
            return source ? (
              <button
                className="inline-citation"
                key={index}
                onClick={() => onSource(source)}
                aria-label={`Open ${source.filename}, page ${source.page}`}
              >
                {source.source_id}
              </button>
            ) : (
              part
            );
          })
        : child,
    );
  }
  return (
    <div className={`message ${message.role}`}>
      <div className="message-author">
        {message.role === "assistant" ? (
          <>
            <span className="spark-icon">
              <Sparkles size={12} />
            </span>
            DocPilot <span className="ai-tag">AI</span>
          </>
        ) : (
          "You"
        )}
      </div>
      <div className="message-body">
        <ReactMarkdown
          components={{
            p: ({ children }) => <p>{citations(children)}</p>,
            li: ({ children }) => <li>{citations(children)}</li>,
          }}
        >
          {message.answer}
        </ReactMarkdown>
      </div>
      {!!message.citations?.length && (
        <div className="citation-list">
          {message.citations.map((source) => (
            <button key={source.source_id} onClick={() => onSource(source)}>
              <FileText size={12} />
              {source.filename}
              <span>p. {source.page}</span>
              <ArrowRight size={11} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
