"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { toast } from "sonner";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  History,
  Loader2,
  Lock,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { cn } from "@/lib/utils";
import api from "@/lib/api";
import type { RiskAuditLogEntry, RiskRecord } from "@/types/api";
import { BandBadge, StatusBadge } from "./band-badge";

function errorDetail(err: unknown, fallback: string): string {
  return (
    (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
    (err instanceof Error ? err.message : fallback)
  );
}

function labelize(raw: string): string {
  return raw.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

// ── Analyze section (§4.2, Appendix C) ───────────────────────────────────

function AnalyzeCard({ risk, onSaved }: { risk: RiskRecord; onSaved: () => void }) {
  const [form, setForm] = useState({
    likelihood: risk.likelihood ?? 3,
    consequence_safety: risk.consequence_safety ?? 1,
    consequence_technical: risk.consequence_technical ?? 1,
    consequence_cost: risk.consequence_cost ?? 1,
    consequence_schedule: risk.consequence_schedule ?? 1,
  });
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    try {
      await api.updateRisk(risk.id, { ...form, rationale: "Analysis pass from Risk Register UI" });
      toast.success("Risk re-scored");
      onSaved();
    } catch (err) {
      toast.error(errorDetail(err, "Failed to save analysis"));
    } finally {
      setSaving(false);
    }
  }

  const fields: Array<{ key: keyof typeof form; label: string }> = [
    { key: "likelihood", label: "Likelihood" },
    { key: "consequence_safety", label: "Safety Consequence" },
    { key: "consequence_technical", label: "Technical Consequence" },
    { key: "consequence_cost", label: "Cost Consequence" },
    { key: "consequence_schedule", label: "Schedule Consequence" },
  ];

  return (
    <div className="bg-card border border-border rounded-lg p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div className="text-sm font-medium">Analyze — Appendix C 5×5 Scoring</div>
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          Score: <span className="font-semibold text-foreground">{risk.score ?? "—"}</span>
          <BandBadge band={risk.band} />
        </div>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {fields.map(({ key, label }) => (
          <div key={key}>
            <label className="text-xs font-medium text-muted-foreground">{label} (1–5)</label>
            <select
              value={form[key]}
              onChange={(e) => setForm({ ...form, [key]: Number(e.target.value) })}
              className="mt-1 w-full rounded-md border border-border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
            >
              {[1, 2, 3, 4, 5].map((v) => (
                <option key={v} value={v}>
                  {v}
                </option>
              ))}
            </select>
          </div>
        ))}
      </div>
      {risk.reported_consequence_category && (
        <p className="text-xs text-muted-foreground">
          Reported consequence: <span className="font-medium text-foreground">
            {labelize(risk.reported_consequence_category)}
          </span>{" "}
          (highest-scoring category, per Appendix C — never averaged with the others)
        </p>
      )}
      <button
        onClick={save}
        disabled={saving}
        className="px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium disabled:opacity-50 flex items-center gap-2"
      >
        {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
        Save Analysis
      </button>
    </div>
  );
}

// ── Handling section (§4.3) ──────────────────────────────────────────────

function HandlingCard({ risk, onSaved }: { risk: RiskRecord; onSaved: () => void }) {
  const [form, setForm] = useState({
    strategy: risk.strategy ?? "mitigate",
    mitigation_plan: risk.mitigation_plan ?? "",
    fallback_action: risk.fallback_action ?? "",
  });
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    try {
      await api.updateRisk(risk.id, form);
      toast.success("Handling plan saved");
      onSaved();
    } catch (err) {
      toast.error(errorDetail(err, "Failed to save handling plan"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="bg-card border border-border rounded-lg p-4 space-y-3">
      <div className="text-sm font-medium">Plan — Handling Strategy (§4.3)</div>
      <div>
        <label className="text-xs font-medium text-muted-foreground">Strategy</label>
        <select
          value={form.strategy}
          onChange={(e) => setForm({ ...form, strategy: e.target.value })}
          className="mt-1 w-full rounded-md border border-border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
        >
          {["mitigate", "avoid", "transfer", "accept", "de_scope"].map((s) => (
            <option key={s} value={s}>
              {labelize(s)}
            </option>
          ))}
        </select>
      </div>
      <div>
        <label className="text-xs font-medium text-muted-foreground">Mitigation Plan</label>
        <textarea
          value={form.mitigation_plan}
          onChange={(e) => setForm({ ...form, mitigation_plan: e.target.value })}
          rows={3}
          className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
        />
      </div>
      <div>
        <label className="text-xs font-medium text-muted-foreground">
          Fallback Action (if primary mitigation falls short)
        </label>
        <textarea
          value={form.fallback_action}
          onChange={(e) => setForm({ ...form, fallback_action: e.target.value })}
          rows={2}
          className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
        />
      </div>
      <button
        onClick={save}
        disabled={saving}
        className="px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium disabled:opacity-50 flex items-center gap-2"
      >
        {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
        Save Handling Plan
      </button>
    </div>
  );
}

// ── Control actions (§4.8) ───────────────────────────────────────────────

function AcceptModal({
  riskId,
  onClose,
  onDone,
}: {
  riskId: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const [form, setForm] = useState({
    accepted_by: "",
    acceptance_rationale: "",
    monitoring_trigger: "",
    reopen_condition: "",
  });
  const mutation = useMutation({
    mutationFn: () => api.acceptRisk(riskId, form),
    onSuccess: () => {
      toast.success("Risk accepted");
      onDone();
    },
    onError: (err) => toast.error(errorDetail(err, "Failed to accept risk")),
  });

  const complete = Object.values(form).every((v) => v.trim().length > 0);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="bg-card border border-border rounded-xl shadow-2xl w-full max-w-md p-6">
        <h2 className="text-lg font-semibold mb-4">Accept Residual Risk (§4.8)</h2>
        <div className="space-y-3">
          {(
            [
              ["accepted_by", "Accepting Official"],
              ["acceptance_rationale", "Rationale"],
              ["monitoring_trigger", "Monitoring Trigger"],
              ["reopen_condition", "Re-open Condition"],
            ] as const
          ).map(([key, label]) => (
            <div key={key}>
              <label className="text-sm font-medium">{label} *</label>
              <input
                value={form[key]}
                onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>
          ))}
        </div>
        <div className="flex gap-2 pt-4">
          <button
            onClick={onClose}
            className="flex-1 px-4 py-2 rounded-md border border-border text-sm hover:bg-secondary transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={() => mutation.mutate()}
            disabled={!complete || mutation.isPending}
            className="flex-1 px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium disabled:opacity-50 flex items-center justify-center gap-2"
          >
            {mutation.isPending && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Accept Risk
          </button>
        </div>
      </div>
    </div>
  );
}

function CloseModal({
  riskId,
  onClose,
  onDone,
}: {
  riskId: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const [evidence, setEvidence] = useState("");
  const mutation = useMutation({
    mutationFn: () => api.closeRisk(riskId, { closure_evidence: evidence }),
    onSuccess: () => {
      toast.success("Risk closed");
      onDone();
    },
    onError: (err) => toast.error(errorDetail(err, "Failed to close risk")),
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="bg-card border border-border rounded-xl shadow-2xl w-full max-w-md p-6">
        <h2 className="text-lg font-semibold mb-1">Close Risk (§4.8)</h2>
        <p className="text-xs text-muted-foreground mb-4">
          Closure requires objective evidence that the risk can no longer occur at all.
        </p>
        <label className="text-sm font-medium">Closure Evidence *</label>
        <textarea
          value={evidence}
          onChange={(e) => setEvidence(e.target.value)}
          rows={3}
          className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
        />
        <div className="flex gap-2 pt-4">
          <button
            onClick={onClose}
            className="flex-1 px-4 py-2 rounded-md border border-border text-sm hover:bg-secondary transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={() => mutation.mutate()}
            disabled={!evidence.trim() || mutation.isPending}
            className="flex-1 px-4 py-2 rounded-md bg-primary text-primary-foreground text-sm font-medium disabled:opacity-50 flex items-center justify-center gap-2"
          >
            {mutation.isPending && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Close Risk
          </button>
        </div>
      </div>
    </div>
  );
}

function ConvertToProblemModal({
  riskId,
  onClose,
  onDone,
}: {
  riskId: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const [form, setForm] = useState({ problem_owner: "", corrective_action_plan: "" });
  const mutation = useMutation({
    mutationFn: () => api.convertRiskToProblem(riskId, form),
    onSuccess: () => {
      toast.success("Converted to a problem");
      onDone();
    },
    onError: (err) => toast.error(errorDetail(err, "Failed to convert risk")),
  });
  const complete = form.problem_owner.trim() && form.corrective_action_plan.trim();

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="bg-card border border-border rounded-xl shadow-2xl w-full max-w-md p-6">
        <h2 className="text-lg font-semibold mb-1">Convert to Problem (§4.8)</h2>
        <p className="text-xs text-muted-foreground mb-4">
          The undesirable event has occurred, or can no longer be stopped or directly controlled.
        </p>
        <div className="space-y-3">
          <div>
            <label className="text-sm font-medium">Problem Owner *</label>
            <input
              value={form.problem_owner}
              onChange={(e) => setForm({ ...form, problem_owner: e.target.value })}
              className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
          <div>
            <label className="text-sm font-medium">Corrective Action Plan *</label>
            <textarea
              value={form.corrective_action_plan}
              onChange={(e) => setForm({ ...form, corrective_action_plan: e.target.value })}
              rows={3}
              className="mt-1 w-full rounded-md border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
        </div>
        <div className="flex gap-2 pt-4">
          <button
            onClick={onClose}
            className="flex-1 px-4 py-2 rounded-md border border-border text-sm hover:bg-secondary transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={() => mutation.mutate()}
            disabled={!complete || mutation.isPending}
            className="flex-1 px-4 py-2 rounded-md bg-destructive text-destructive-foreground text-sm font-medium disabled:opacity-50 flex items-center justify-center gap-2"
          >
            {mutation.isPending && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            Convert to Problem
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Main detail view ──────────────────────────────────────────────────────

export function RiskDetail({ riskId }: { riskId: string }) {
  const qc = useQueryClient();
  const [modal, setModal] = useState<"accept" | "close" | "problem" | null>(null);

  const { data: risk, isLoading } = useQuery<RiskRecord>({
    queryKey: ["risk", riskId],
    queryFn: () => api.getRisk(riskId),
  });

  const { data: auditData } = useQuery({
    queryKey: ["risk-audit", riskId],
    queryFn: () => api.getRiskAuditLog(riskId, { page_size: 20 }),
    enabled: !!risk,
  });

  function refresh() {
    setModal(null);
    qc.invalidateQueries({ queryKey: ["risk", riskId] });
    qc.invalidateQueries({ queryKey: ["risk-audit", riskId] });
    qc.invalidateQueries({ queryKey: ["risk-register-risks"] });
    qc.invalidateQueries({ queryKey: ["risk-register-stats"] });
  }

  if (isLoading || !risk) {
    return (
      <div className="flex items-center justify-center py-24">
        <Loader2 className="w-6 h-6 animate-spin text-muted-foreground" />
      </div>
    );
  }

  const auditEntries: RiskAuditLogEntry[] = auditData?.items ?? [];
  const isTerminal = risk.status === "closed" || risk.status === "problem";
  const canAccept = !isTerminal;
  const canClose = risk.status !== "closed";

  return (
    <div className="space-y-6 max-w-4xl">
      <Link
        href="/dashboard/risk-register"
        className="flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground w-fit"
      >
        <ArrowLeft className="w-3.5 h-3.5" />
        Back to Risk Register
      </Link>

      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs text-muted-foreground font-mono">{risk.risk_id}</span>
            <BandBadge band={risk.band} />
            <StatusBadge status={risk.status} />
          </div>
          <h1 className="text-xl font-bold tracking-tight mt-1">{risk.title}</h1>
          <p className="text-sm text-muted-foreground mt-1 max-w-2xl">{risk.risk_statement}</p>
        </div>
      </div>

      {risk.requires_escalation && (
        <div className="flex items-start gap-2 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-400">
          <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
          <div>
            <div className="font-medium">Escalated — §4.7 automatic trigger, no discretion</div>
            <div className="text-xs mt-1 opacity-90">
              {risk.escalation_reasons.map((r) => labelize(String(r))).join(", ")}
            </div>
          </div>
        </div>
      )}

      {risk.is_stale && (
        <div className="flex items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-700 dark:text-amber-400">
          <Clock className="w-4 h-4 shrink-0" />
          No owner update in 45+ days — flagged stale per §4.4, on the PRB exception report.
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
        <div className="bg-card border border-border rounded-lg p-3">
          <div className="text-xs text-muted-foreground">Owner</div>
          <div className="font-medium">{risk.owner_name}</div>
        </div>
        <div className="bg-card border border-border rounded-lg p-3">
          <div className="text-xs text-muted-foreground">IPT Domain</div>
          <div className="font-medium">{risk.ipt_domain}</div>
        </div>
        <div className="bg-card border border-border rounded-lg p-3">
          <div className="text-xs text-muted-foreground">Primary Type</div>
          <div className="font-medium">{labelize(risk.primary_type)}</div>
        </div>
        <div className="bg-card border border-border rounded-lg p-3">
          <div className="text-xs text-muted-foreground">Source</div>
          <div className="font-medium">{labelize(risk.source)}</div>
        </div>
      </div>

      <AnalyzeCard risk={risk} onSaved={refresh} />
      <HandlingCard risk={risk} onSaved={refresh} />

      <div className="bg-card border border-border rounded-lg p-4">
        <div className="text-sm font-medium mb-3">Control — Acceptance / Closure / Problem Conversion (§4.8)</div>
        {isTerminal ? (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Lock className="w-3.5 h-3.5" />
            {risk.status === "closed"
              ? "This risk is closed."
              : "This risk has been converted to a problem and is tracked under corrective action."}
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => setModal("accept")}
              disabled={!canAccept}
              className="flex items-center gap-2 px-4 py-2 rounded-md border border-border text-sm hover:bg-secondary transition-colors disabled:opacity-50"
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
              Accept
            </button>
            <button
              onClick={() => setModal("close")}
              disabled={!canClose}
              className="flex items-center gap-2 px-4 py-2 rounded-md border border-border text-sm hover:bg-secondary transition-colors disabled:opacity-50"
            >
              <XCircle className="w-3.5 h-3.5 text-muted-foreground" />
              Close
            </button>
            <button
              onClick={() => setModal("problem")}
              className="flex items-center gap-2 px-4 py-2 rounded-md border border-destructive/30 text-destructive text-sm hover:bg-destructive/10 transition-colors"
            >
              <ShieldAlert className="w-3.5 h-3.5" />
              Convert to Problem
            </button>
          </div>
        )}
      </div>

      {risk.score_history.length > 0 && (
        <div className="bg-card border border-border rounded-lg p-4">
          <div className="text-sm font-medium mb-3 flex items-center gap-2">
            <History className="w-3.5 h-3.5" />
            Score History
          </div>
          <div className="space-y-1.5">
            {[...risk.score_history].reverse().map((entry, i) => {
              const e = entry as { at: string; score: number | null; band: string };
              return (
                <div key={i} className="flex items-center justify-between text-xs px-2 py-1.5 rounded bg-secondary/40">
                  <span className="text-muted-foreground">{new Date(e.at).toLocaleString()}</span>
                  <div className="flex items-center gap-2">
                    <span>Score: {e.score ?? "—"}</span>
                    <BandBadge band={e.band} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <div className="bg-card border border-border rounded-lg p-4">
        <div className="text-sm font-medium mb-3">Audit Trail (§5.2 — immutable)</div>
        {auditEntries.length === 0 ? (
          <p className="text-xs text-muted-foreground">No changes recorded yet.</p>
        ) : (
          <div className="space-y-1.5">
            {auditEntries.map((e) => (
              <div key={e.id} className="text-xs px-2 py-1.5 rounded bg-secondary/40">
                <span className="font-medium">{labelize(e.field_name)}</span>{" "}
                <span className="text-muted-foreground">
                  {e.prior_value ?? "—"} → {e.new_value ?? "—"}
                </span>
                <span className="text-muted-foreground/70 ml-2">
                  {new Date(e.created_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {modal === "accept" && (
        <AcceptModal riskId={risk.id} onClose={() => setModal(null)} onDone={refresh} />
      )}
      {modal === "close" && (
        <CloseModal riskId={risk.id} onClose={() => setModal(null)} onDone={refresh} />
      )}
      {modal === "problem" && (
        <ConvertToProblemModal riskId={risk.id} onClose={() => setModal(null)} onDone={refresh} />
      )}
    </div>
  );
}
