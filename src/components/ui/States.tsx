import { Button } from "./Button";

export function EmptyState({ title, body, children }: { title: string; body?: string; children?: React.ReactNode }) {
  return (
    <div className="card flex flex-col items-center gap-3 p-8 text-center">
      <p className="text-base font-semibold">{title}</p>
      {body && <p className="max-w-md text-sm text-muted">{body}</p>}
      {children && <div className="flex flex-wrap justify-center gap-2">{children}</div>}
    </div>
  );
}

export function ErrorState({
  title = "Something went wrong",
  code,
  message,
  hint,
  requestId,
  onRetry,
  children,
}: {
  title?: string;
  code?: string;
  message: string;
  hint?: string;
  requestId?: string;
  onRetry?: () => void;
  children?: React.ReactNode;
}) {
  return (
    <div role="alert" className="card border-danger/50 p-4">
      <p className="font-semibold text-danger">
        <span aria-hidden>⚠ </span>
        {title}
        {code && <span className="ml-2 font-mono text-xs text-muted">{code}</span>}
      </p>
      <p className="mt-1 text-sm">{message}</p>
      {hint && <p className="mt-1 text-sm text-muted">{hint}</p>}
      {requestId && <p className="mt-1 font-mono text-xs text-muted">request id: {requestId}</p>}
      {(onRetry || children) && (
        <div className="mt-3 flex flex-wrap gap-2">
          {onRetry && (
            <Button size="sm" variant="secondary" onClick={onRetry}>
              Try again
            </Button>
          )}
          {children}
        </div>
      )}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden className={`pulse rounded-[10px] bg-surface-2 ${className}`} />;
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-sm text-muted">
      <span aria-hidden className="h-4 w-4 animate-spin rounded-full border-2 border-border border-t-primary" />
      {label}
    </span>
  );
}
