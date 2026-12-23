import { useEffect, useRef, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, CircleHelp, ExternalLink, FileSearch, Info, X } from "lucide-react";
import type { Source, Status } from "./types";

export const STATUS: Record<Status, { text: string; cls: string; Icon: typeof Info }> = {
  needs_confirmation: { text: "확인 필요", cls: "warn", Icon: AlertTriangle },
  missing: { text: "정보 부족", cls: "gray", Icon: CircleHelp },
  external_required: { text: "외부 확인 필요", cls: "navy", Icon: FileSearch },
  consistent: { text: "문서 내 일치", cls: "teal", Icon: CheckCircle2 },
  not_applicable: { text: "해당 없음", cls: "gray", Icon: Info },
};

export function Badge({ s }: { s: Status }) {
  const { text, cls, Icon } = STATUS[s];
  return (
    <span className={`badge ${cls}`}>
      <Icon size={14} aria-hidden />
      {text}
    </span>
  );
}

export function ErrorBox({ children, retry }: { children: ReactNode; retry?: () => void }) {
  return (
    <div className="error" role="alert">
      <AlertTriangle size={18} aria-hidden />
      <span>{children}</span>
      {retry && (
        <button className="link" onClick={retry}>
          다시 시도
        </button>
      )}
    </div>
  );
}

const date = (s: string) => s?.replace(/^(\d{4})-(\d{2})-(\d{2})$/, (_, y, m, d) => `${y}. ${+m}. ${+d}.`);

/** 모델 확률은 반올림해도 100%로 보이지 않게 한다. 확정으로 읽히는 것을 막는다. */
export const sure = (p: number) => Math.min(99, Math.round(p * 100));

export function Sources({ items }: { items: Source[] }) {
  const found = items.filter((s) => s.found_by === "search");
  return (
    <>
      <SourceList title="공식 근거" items={items.filter((s) => s.found_by !== "search")} />
      <SourceList title="검색으로 찾은 조문 (관련 여부를 직접 확인)" items={found} />
    </>
  );
}

function SourceList({ title, items }: { title: string; items: Source[] }) {
  if (!items.length) return null;
  return (
    <div className="sources">
      <h4>{title}</h4>
      {items.map((s) => (
        <details key={s.law + s.article}>
          <summary>
            {s.law} {s.article} <span>{s.title}</span>
          </summary>
          <blockquote>{s.quote}</blockquote>
          <p className="meta">
            시행 {date(s.effective_from)}
            {s.checked_at && ` · 확인 ${date(s.checked_at)}`} ·{" "}
            <a href={s.url} target="_blank" rel="noreferrer">
              국가법령정보에서 보기
              <ExternalLink size={13} aria-hidden />
            </a>
          </p>
        </details>
      ))}
    </div>
  );
}

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      aria-label={title}
    >
      <div className="dialog-head">
        <h2>{title}</h2>
        <button className="icon" onClick={onClose} aria-label="닫기">
          <X size={20} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
