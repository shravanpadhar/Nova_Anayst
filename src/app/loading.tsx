export default function Loading() {
  return (
    <div className="mx-auto max-w-5xl space-y-4 p-6" role="status" aria-busy="true" aria-label="Loading">
      <div className="pulse h-10 w-1/3 rounded-[10px] bg-surface-2" />
      <div className="pulse h-40 rounded-[14px] bg-surface-2" />
      <div className="pulse h-64 rounded-[14px] bg-surface-2" />
    </div>
  );
}
