export function StatusBadge({ status, paid }: { status: string; paid: boolean }) {
  const [label, cls] = paid
    ? ["Purchased", "bg-ok text-accent-ink"]
    : status === "preview_ready"
      ? ["Preview Ready", "bg-accent text-accent-ink"]
      : status === "failed"
        ? ["Needs Attention", "bg-thread text-accent-ink"]
        : ["Working On It", "bg-paper-3 text-ink"];
  return <span className={`inline-block rounded-full px-3 py-0.5 text-sm font-semibold ${cls}`}>{label}</span>;
}
