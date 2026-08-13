import { cn } from "@/lib/utils";

const BAND_LABEL: Record<string, string> = {
  red: "Red",
  yellow: "Yellow",
  green: "Green",
  watch: "Watch",
};

const BAND_CLASSES: Record<string, string> = {
  red: "bg-red-500/15 text-red-600 dark:text-red-400",
  yellow: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
  green: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
  watch: "bg-slate-200 text-slate-500 dark:bg-slate-700 dark:text-slate-400",
};

export function BandBadge({ band }: { band: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-semibold",
        BAND_CLASSES[band] ?? BAND_CLASSES.watch
      )}
    >
      <span className={cn("w-1.5 h-1.5 rounded-full", `bg-current`)} />
      {BAND_LABEL[band] ?? band}
    </span>
  );
}

const STATUS_LABEL: Record<string, string> = {
  open: "Open",
  mitigating: "Mitigating",
  accepted: "Accepted",
  closed: "Closed",
  problem: "Problem",
  watch: "Watch",
};

export function StatusBadge({ status }: { status: string }) {
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-secondary text-secondary-foreground">
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}
