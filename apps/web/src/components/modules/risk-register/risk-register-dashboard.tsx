"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { toast } from "sonner";
import {
  AlertTriangle,
  ChevronRight,
  Clock,
  Filter,
  Loader2,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { cn } from "@/lib/utils";
import api from "@/lib/api";
import type { RiskDashboardStats, RiskPrimaryType as RiskPrimaryTypeT, RiskRecord } from "@/types/api";
import { BandBadge, StatusBadge } from "./band-badge";

// ── KPI tile ───────────────────────────────────────────────────────────────

function KpiTile({
  label,
  value,
  sub,
  icon: Icon,
  color = "text-foreground",
}: {
  label: string;
  value: string | number;
  sub?: string;
  icon: React.ElementType;
  color?: string;
}) {
  return (
    <div className="bg-card border border-border rounded-lg p-4 flex gap-3 items-start">
      <div className="w-9 h-9 rounded-md bg-secondary flex items-center justify-center shrink-0">
        <Icon className={cn("w-4.5 h-4.5", color)} />
      </div>
      <div>
        <div className={cn("text-2xl font-bold tracking-tight", color)}>{value}</div>
        <div className="text-xs text-muted-foreground leading-tight">{label}</div>
        {sub && <div className="text-[10px] text-muted-foreground/70 mt-0.5">{sub}</div>}
      </div>
    </div>
  );
}

// ── Band distribution strip ──────────────────────────────────────────────

function BandDistribution({ counts }: { counts: RiskDashboardStats["band_counts"] }) {
  const total = Object.values(counts).reduce((a, b) => a + b, 0) || 1;
  const order: Array<{ key: keyof typeof counts; color: string; label: string }> = [
    { key: "red", color: "bg-red-500", label: "Red" },
    { key: "yellow", color: "bg-amber-500", label: "Yellow" },
    { key: "green", color: "bg-emerald-500", label: "Green" },
    { key: "watch", color: "bg-slate-400", label: "Watch" },
  ];
  return (
    <div className="bg-card border border-border rounded-lg p-4">
      <div className="text-sm font-medium mb-3">Risk Score Distribution — Appendix C 5×5 Bands</div>
      <div className="flex h-3 rounded-full overflow-hidden bg-secondary">
        {order.map(({ key, color }) => {
          const n = counts[key] ?? 0;
          const pct = (n / total) * 100;
          return pct > 0 ? <div key={key} className={color} style={{ width: `${pct}%` }} /> : null;
        })}
      </div>
      <div className="flex flex-wrap gap-4 mt-3">
        {order.map(({ key, color, label }) => (
          <div key={key} className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <span className={cn("w-2 h-2 rounded-full", color)} />
            {label} <span className="font-semibold text-foreground">{counts[key] ?? 0}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

// ── New risk modal (Identify, §4.1) ──────────────────────────────────────

const PRIMARY_TYPES: RiskPrimaryTypeT[] = [
  "safety",
  "technical_hardware",
  "technical_software",
  "programmatic",
  "supportability",
  "cost",
  "schedule",
];

const ENTERPRISE_DIMENSIONS = [
  "certification_qualification",
  "technical_engineering",
  "programmatic_contractual",
  "operational_strategic",
  "enterprise_integration",
] as const;

function labelize(raw: string): string {
  return raw.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function NewRiskModal({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [form, setForm] = useState({
    title: "",
    risk_statement: "",
    identified_by: "",
    source: "engineering_analysis",
    owner_name: "",
    ipt_domain: "M&S",
    primary_type: "technical_hardware" as RiskPrimaryTypeT,
    enterprise_dimension: "technical_engineering" as (typeof ENTERPRISE_DIMENSIONS)[number],
    cascade_flag: false,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await api.createRisk(form);
      toast.success("Risk identified and added to the register");
      onSaved();
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        (err instanceof Error ? err.message : "Failed to create risk");
      setError(detail);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="bg-card border border-border rounded-xl shadow-2xl w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto">
        <h2 className="text-lg font-semibold mb-1">Identify a New Risk</h2>
        <p className="text-xs text-muted-foreground mb-4">
          Per §4.1: state the condition, the possible departure event, and its consequence.
        </p>
        <form onSubmit={submit} className="space-y-3">
          <div>
            <label className="text-sm font-medium">Title *</label>
            <input
              autoFocus
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              placeholder="Docking interface qualification slip"
              className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <div>
            <label className="text-sm font-medium">Risk Statement *</label>
            <textarea
              value={form.risk_statement}
              onChange={(e) => setForm({ ...form, risk_statement: e.target.value })}
              placeholder="Given [condition], there is a possibility that [event], which would result in [consequence]."
              rows={3}
              className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-sm font-medium">Identified By *</label>
              <input
                value={form.identified_by}
                onChange={(e) => setForm({ ...form, identified_by: e.target.value })}
                className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>
            <div>
              <label className="text-sm font-medium">Owner *</label>
              <input
                value={form.owner_name}
                onChange={(e) => setForm({ ...form, owner_name: e.target.value })}
                className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-sm font-medium">IPT Domain</label>
              <input
                value={form.ipt_domain}
                onChange={(e) => setForm({ ...form, ipt_domain: e.target.value })}
                placeholder="M&S / PP&C / S&MA / Medical"
                className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>
            <div>
              <label className="text-sm font-medium">Source</label>
              <input
                value={form.source}
                onChange={(e) => setForm({ ...form, source: e.target.value })}
                className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-sm font-medium">Primary Type</label>
              <select
                value={form.primary_type}
                onChange={(e) => setForm({ ...form, primary_type: e.target.value as RiskPrimaryTypeT })}
                className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              >
                {PRIMARY_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {labelize(t)}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-sm font-medium">Enterprise Dimension</label>
              <select
                value={form.enterprise_dimension}
                onChange={(e) =>
                  setForm({
                    ...form,
                    enterprise_dimension: e.target.value as (typeof ENTERPRISE_DIMENSIONS)[number],
                  })
                }
                className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              >
                {ENTERPRISE_DIMENSIONS.map((d) => (
                  <option key={d} value={d}>
                    {labelize(d)}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={form.cascade_flag}
              onChange={(e) => setForm({ ...form, cascade_flag: e.target.checked })}
            />
            Implications reach past Phase 01 (cascade flag — escalates automatically, §4.7)
          </label>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <div className="flex gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 px-4 py-2 rounded-md border border-border text-sm hover:bg-secondary transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving || !form.title.trim() || !form.risk_statement.trim()}
              className="flex-1 px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium disabled:opacity-50 flex items-center justify-center gap-2"
            >
              {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
              Add to Register
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Main dashboard ─────────────────────────────────────────────────────────

export function RiskRegisterDashboard() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [bandFilter, setBandFilter] = useState<"" | "red" | "yellow" | "green" | "watch">("");
  const [showModal, setShowModal] = useState(false);

  const { data: stats } = useQuery<RiskDashboardStats>({
    queryKey: ["risk-register-stats"],
    queryFn: () => api.getRiskRegisterDashboard(),
    refetchInterval: 30_000,
  });

  const { data: risksData, isLoading } = useQuery({
    queryKey: ["risk-register-risks", search, bandFilter],
    queryFn: () =>
      api.listRisks({
        search: search || undefined,
        band: bandFilter || undefined,
        page_size: 50,
      }),
  });

  const risks: RiskRecord[] = risksData?.items ?? [];

  function handleSaved() {
    setShowModal(false);
    qc.invalidateQueries({ queryKey: ["risk-register-risks"] });
    qc.invalidateQueries({ queryKey: ["risk-register-stats"] });
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <div className="flex items-center gap-2">
            <ShieldAlert className="w-5 h-5 text-primary" />
            <h1 className="text-xl font-bold tracking-tight">Risk Register</h1>
          </div>
          <p className="text-sm text-muted-foreground mt-0.5">
            Continuous Risk Management Engine — CLD-RMP-0001, Identify → Analyze → Plan → Track → Control.
          </p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="flex items-center gap-2 px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium"
        >
          <Plus className="w-3.5 h-3.5" />
          Identify Risk
        </button>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <KpiTile label="Total Risks" value={stats?.total_risks ?? "—"} icon={ShieldCheck} />
        <KpiTile
          label="Requires Escalation"
          value={stats?.escalation_count ?? "—"}
          icon={AlertTriangle}
          color="text-red-500"
          sub="§4.7 — no discretion"
        />
        <KpiTile
          label="Stale (45+ days)"
          value={stats?.stale_count ?? "—"}
          icon={Clock}
          color="text-amber-500"
          sub="§4.4"
        />
        <KpiTile
          label="Realized Problems"
          value={stats?.problem_count ?? "—"}
          icon={AlertTriangle}
          color="text-orange-500"
        />
      </div>

      {stats && <BandDistribution counts={stats.band_counts} />}

      {stats && stats.top_risks.length > 0 && (
        <div className="bg-card border border-border rounded-lg p-4">
          <div className="text-sm font-medium mb-3">Top Risks — §4.10 Quarterly Report Slate</div>
          <div className="space-y-1.5">
            {stats.top_risks.map((r) => (
              <Link
                key={r.id}
                href={`/dashboard/risk-register/${r.id}`}
                className="flex items-center justify-between px-3 py-2 rounded-md hover:bg-secondary/50 transition-colors text-sm"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <BandBadge band={r.band} />
                  <span className="text-muted-foreground text-xs shrink-0">{r.risk_id}</span>
                  <span className="truncate">{r.title}</span>
                </div>
                <ChevronRight className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
              </Link>
            ))}
          </div>
        </div>
      )}

      <div className="flex items-center gap-3">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search title or risk ID…"
            className="w-full pl-9 pr-3 py-2 text-sm rounded-md border border-border bg-background focus:outline-none focus:ring-2 focus:ring-primary"
          />
        </div>
        <div className="flex items-center gap-1">
          <Filter className="w-3.5 h-3.5 text-muted-foreground" />
          {(["", "red", "yellow", "green", "watch"] as const).map((b) => (
            <button
              key={b}
              onClick={() => setBandFilter(b)}
              className={cn(
                "px-3 py-1.5 rounded-md text-xs font-medium transition-colors capitalize",
                bandFilter === b
                  ? "bg-primary text-primary-foreground"
                  : "border border-border hover:bg-secondary text-muted-foreground"
              )}
            >
              {b || "All"}
            </button>
          ))}
        </div>
      </div>

      <div className="bg-card border border-border rounded-lg overflow-hidden">
        {isLoading ? (
          <div className="flex items-center justify-center py-16">
            <Loader2 className="w-6 h-6 animate-spin text-muted-foreground" />
          </div>
        ) : risks.length === 0 ? (
          <div className="text-center py-16 text-muted-foreground">
            <ShieldAlert className="w-10 h-10 mx-auto mb-3 opacity-20" />
            <p className="text-sm font-medium">No risks yet</p>
            <p className="text-xs mt-1">Identify a risk to start the register.</p>
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border bg-secondary/40">
                <th className="text-left px-4 py-2.5 font-medium text-muted-foreground text-xs">Risk</th>
                <th className="text-left px-3 py-2.5 font-medium text-muted-foreground text-xs">Band</th>
                <th className="text-left px-3 py-2.5 font-medium text-muted-foreground text-xs hidden sm:table-cell">
                  Score
                </th>
                <th className="text-left px-3 py-2.5 font-medium text-muted-foreground text-xs hidden md:table-cell">
                  Status
                </th>
                <th className="text-left px-3 py-2.5 font-medium text-muted-foreground text-xs hidden lg:table-cell">
                  Owner
                </th>
                <th className="w-8" />
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {risks.map((r) => (
                <tr key={r.id} className="hover:bg-secondary/30 transition-colors">
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      {r.requires_escalation && (
                        <AlertTriangle className="w-3 h-3 text-red-500 shrink-0" />
                      )}
                      <div>
                        <div className="font-medium text-sm">{r.title}</div>
                        <div className="text-xs text-muted-foreground">{r.risk_id}</div>
                      </div>
                    </div>
                  </td>
                  <td className="px-3 py-3">
                    <BandBadge band={r.band} />
                  </td>
                  <td className="px-3 py-3 hidden sm:table-cell text-xs">{r.score ?? "—"}</td>
                  <td className="px-3 py-3 hidden md:table-cell">
                    <StatusBadge status={r.status} />
                  </td>
                  <td className="px-3 py-3 hidden lg:table-cell text-xs text-muted-foreground">
                    {r.owner_name}
                  </td>
                  <td className="pr-3 py-3">
                    <Link
                      href={`/dashboard/risk-register/${r.id}`}
                      className="flex items-center justify-center w-7 h-7 rounded-md hover:bg-secondary transition-colors text-muted-foreground hover:text-foreground"
                    >
                      <ChevronRight className="w-3.5 h-3.5" />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {showModal && <NewRiskModal onClose={() => setShowModal(false)} onSaved={handleSaved} />}
    </div>
  );
}
