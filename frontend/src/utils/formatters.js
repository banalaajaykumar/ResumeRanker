export function getScoreTheme(score) {
  const n = Number(score || 0);
  if (n >= 75) {
    return {
      badge: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
      bar: "from-emerald-500 to-teal-400",
      text: "text-emerald-400",
      ring: "stroke-emerald-400"
    };
  }
  if (n >= 50) {
    return {
      badge: "border-amber-500/30 bg-amber-500/10 text-amber-300",
      bar: "from-amber-500 to-orange-400",
      text: "text-amber-400",
      ring: "stroke-amber-400"
    };
  }
  return {
    badge: "border-rose-500/30 bg-rose-500/10 text-rose-300",
    bar: "from-rose-500 to-pink-500",
    text: "text-rose-400",
    ring: "stroke-rose-400"
  };
}

export function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatDateTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit"
  });
}

export function getInitials(name) {
  const parts = String(name || "U")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return "U";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}
