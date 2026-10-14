"use client";
import { useState } from "react";
import { AlertCircle, LoaderCircle, Download } from "lucide-react";
import { download } from "@/lib/presentation";
export function Badge({ value }: { value: string }) {
  return (
    <span className={`badge ${value.toLowerCase()}`}>
      {value.replaceAll("_", " ")}
    </span>
  );
}
export function Notice({
  children,
  retry,
}: {
  children: React.ReactNode;
  retry?: () => void;
}) {
  return (
    <div className="notice" role="alert">
      <AlertCircle size={17} />
      <span>{children}</span>
      {retry && <button onClick={retry}>Retry</button>}
    </div>
  );
}
export function Loading({
  text = "Loading recorded evidence…",
}: {
  text?: string;
}) {
  return (
    <div className="loading" role="status">
      <LoaderCircle size={18} className="spin" />
      {text}
    </div>
  );
}
export function Empty({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="empty">
      <span className="empty-mark">[ · ]</span>
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}
export function Log({ text, name }: { text: string; name: string }) {
  const [limit, setLimit] = useState(12000);
  return (
    <div className="log">
      <div className="log-toolbar">
        <span>
          {name} · {text.length.toLocaleString()} characters
        </span>
        <button
          aria-label={`Download ${name}`}
          onClick={() => download(name + ".txt", text)}
        >
          <Download size={14} />
          Download
        </button>
      </div>
      <pre>{text.slice(0, limit) || "(empty)"}</pre>
      {text.length > limit && (
        <button onClick={() => setLimit((n) => n + 32000)}>
          Show next 32,000 characters ({text.length - limit} remaining)
        </button>
      )}
    </div>
  );
}
