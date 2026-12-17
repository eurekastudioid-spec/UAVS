const dateTimeFormatter = new Intl.DateTimeFormat("id-ID", {
  dateStyle: "medium",
  timeStyle: "medium",
});

const timeFormatter = new Intl.DateTimeFormat("id-ID", {
  timeStyle: "medium",
});

const numberFormatter = new Intl.NumberFormat("id-ID");

export function formatDateTime(value: Date | string): string {
  const date = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(date.getTime())) {
    return "Tidak valid";
  }
  return dateTimeFormatter.format(date);
}

export function formatTime(value: Date | string): string {
  const date = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(date.getTime())) {
    return "Tidak valid";
  }
  return timeFormatter.format(date);
}

export function dialectLabel(dialect: string | null | undefined): string {
  if (dialect === "postgresql") {
    return "PostgreSQL";
  }
  if (dialect === "sqlite") {
    return "SQLite";
  }
  return dialect || "Tidak diketahui";
}

/** Format a duration in seconds as mm:ss or h:mm:ss. Zero is a real value, not "unknown". */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return "Tidak tersedia";
  }
  const total = Math.round(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const rest = total % 60;
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}`;
  }
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "Tidak tersedia";
  }
  if (bytes < 1024) {
    return `${numberFormatter.format(bytes)} B`;
  }
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024;
  let unitIndex = 0;
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024;
    unitIndex += 1;
  }
  return `${value.toLocaleString("id-ID", { maximumFractionDigits: value >= 100 ? 0 : 1 })} ${units[unitIndex]}`;
}

export function formatNumber(value: number): string {
  return numberFormatter.format(value);
}
