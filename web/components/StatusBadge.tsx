export function StatusBadge({ status, paid }: { status: string; paid: boolean }) {
  const [label, cls] = paid
    ? ["Purchased", "bg-ok text-white"]
    : status === "preview_ready"
      ? ["Preview Ready", "bg-navy text-white"]
      : status === "failed"
        ? ["Needs Attention", "bg-thread text-white"]
        : ["Working On It", "bg-line text-ink"];
  return <span className={`inline-block rounded px-2 py-0.5 text-sm font-semibold ${cls}`}>{label}</span>;
}
