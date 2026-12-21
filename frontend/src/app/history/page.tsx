'use client';

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import {
  History,
  AlertCircle,
  CheckCircle,
  GitBranch,
  RefreshCw,
  Download,
  ChevronDown,
  ChevronUp,
  XCircle,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { CodeViewerModal } from '@/components/ui/code-viewer-modal';

function extractDiffFilePath(diff?: string): string | null {
  if (!diff) return null;
  const match = diff.match(/^(?:---|\+\+\+)\s+(?:a\/|b\/)?([^\s\t\n]+)/m);
  if (!match || match[1] === '/dev/null') return null;
  return match[1];
}

interface Change {
  id: string;
  publicId: string;
  projectPublicId: string | null;
  description: string;
  type: string;
  risk: string;
  status: string;
  branch: string;
  approved: string;
  decision: string | null;
  tests: string;
  timestamp: string;
  icon: any;
  color: string;
  raw: any;
}

function riskLabel(h: any): string {
  if (typeof h.risk_score === 'number') {
    return h.risk_score < 30 ? 'Low' : h.risk_score < 60 ? 'Medium' : 'High';
  }
  return h.risk_classification
    ? h.risk_classification.charAt(0).toUpperCase() + h.risk_classification.slice(1)
    : 'Medium';
}

async function loadHistory(): Promise<Change[]> {
  try {
    const data = await api.getHistory();
    const items = data.history || data.items || data || [];
    return items.map((h: any, i: number) => {
      const report = h.validation_report || {};
      const validated = h.status === 'validated' || h.status === 'applied';
      const failed = h.status === 'validation_failed';
      return {
        id: h.public_id || h.id || `CHG-${String(i + 1).padStart(3, '0')}`,
        publicId: h.public_id || String(h.id),
        projectPublicId: h.project_public_id || null,
        description: h.description || 'Change',
        type: h.mode ? `Mode ${h.mode}` : 'Patch',
        risk: riskLabel(h),
        status: h.status || 'pending',
        branch: h.branch || `ai-cleaner/${h.public_id || h.id}`,
        approved: h.decision ? `${h.decision} by ${h.decided_by || 'system'}` : 'Pending',
        decision: h.decision || null,
        tests: validated
          ? `Validated (${report.steps?.length ?? 12} steps, ${report.runtime || 'sandbox'}, isolated=${report.isolated})`
          : failed
            ? `Validation failed (${report.runtime || 'sandbox'})`
            : 'Not yet validated',
        timestamp: h.created_at || h.approved_at || '—',
        icon: validated || h.decision === 'approved' ? CheckCircle : failed ? XCircle : AlertCircle,
        color: validated || h.decision === 'approved' ? 'text-linear-success' : failed ? 'text-red-400' : 'text-linear-inkMuted',
        raw: h,
      };
    });
  } catch {
    return [];
  }
}

function KeyValue({ label, value }: { label: string; value: any }) {
  if (value === null || value === undefined || value === '') return null;
  return (
    <div className="p-2.5 rounded-md bg-linear-surface1 border border-linear-hairline/60">
      <p className="text-[10px] uppercase tracking-wider text-linear-inkSubtle font-medium mb-0.5">{label}</p>
      <div className="text-[11px] text-linear-ink break-words whitespace-pre-wrap">{value}</div>
    </div>
  );
}

function RiskFactors({ factors }: { factors: any }) {
  if (!factors || typeof factors !== 'object') return null;
  const entries = Object.entries(factors);
  if (!entries.length) return null;
  return (
    <div className="space-y-2">
      <h4 className="text-[11px] font-semibold uppercase tracking-wider text-linear-inkSubtle">
        5-Factor Risk Breakdown
      </h4>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
        {entries.map(([key, raw]: any) => {
          const f = raw || {};
          const value = typeof f === 'object' ? f.value : raw;
          return (
            <div key={key} className="p-2.5 rounded-md bg-linear-surface1 border border-linear-hairline/60">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-medium text-linear-ink">{key.replace(/_/g, ' ')}</span>
                <span className="text-[11px] font-mono text-linear-inkMuted">
                  {value}{typeof f.weight === 'number' ? ` × ${f.weight}` : ''}
                </span>
              </div>
              <div className="h-1.5 rounded bg-linear-surface2 mt-1.5 overflow-hidden">
                <div
                  className="h-full bg-linear-primary"
                  style={{ width: `${Math.max(0, Math.min(100, Number(value) || 0))}%` }}
                />
              </div>
              {f.rationale && (
                <p className="text-[10px] text-linear-inkSubtle mt-1 leading-relaxed">{f.rationale}</p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function ValidationSteps({ report }: { report: any }) {
  const steps = report?.steps || [];
  if (!steps.length) return null;
  return (
    <div className="space-y-2">
      <h4 className="text-[11px] font-semibold uppercase tracking-wider text-linear-inkSubtle">
        Validation Pipeline ({steps.filter((s: any) => s.passed).length}/{steps.length} passed ·{' '}
        runtime={report.runtime || 'unavailable'} · isolated={String(report.isolated)})
      </h4>
      <div className="space-y-1.5">
        {steps.map((step: any, idx: number) => (
          <div
            key={idx}
            className="p-2 rounded-md bg-linear-surface1 border border-linear-hairline/60 flex items-start gap-2"
          >
            {step.passed ? (
              <CheckCircle className="w-3.5 h-3.5 text-linear-success shrink-0 mt-0.5" />
            ) : (
              <XCircle className="w-3.5 h-3.5 text-red-400 shrink-0 mt-0.5" />
            )}
            <div className="min-w-0">
              <p className="text-[11px] font-medium text-linear-ink">{step.name}</p>
              <p className="text-[10px] text-linear-inkSubtle break-words whitespace-pre-wrap">{step.detail}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function ChangeHistory() {
  const [changes, setChanges] = useState<Change[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [bulkValidating, setBulkValidating] = useState(false);
  const [openProjectId, setOpenProjectId] = useState<string>('');
  const [openFile, setOpenFile] = useState<{ path: string; full_path?: string; content: string } | null>(null);
  const [fileLoading, setFileLoading] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);

  const handleOpenFile = async (projId: string, filePath: string) => {
    setOpenProjectId(projId);
    setFileLoading(true);
    setFileError(null);
    try {
      const res = await api.getFileContent(projId, filePath);
      setOpenFile(res);
    } catch (err) {
      setFileError((err as Error).message);
    } finally {
      setFileLoading(false);
    }
  };
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const refresh = async () => {
    const c = await loadHistory();
    setChanges(c);
    setLoading(false);
  };

  useEffect(() => {
    refresh();
  }, []);

  const handleRefresh = () => {
    setLoading(true);
    refresh();
  };

  const handleDecision = async (change: Change, decision: 'approved' | 'rejected') => {
    setBusyId(change.publicId);
    try {
      await api.approvePatch(change.publicId, {
        decision,
        decided_by: 'developer',
      });
      await refresh();
    } catch (err) {
      alert(`Could not record decision: ${(err as Error).message}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleValidate = async (change: Change) => {
    if (!change.projectPublicId) {
      alert('Missing project reference for this patch.');
      return;
    }
    setBusyId(change.publicId);
    try {
      const report = await api.runValidation(change.projectPublicId, change.publicId);
      const passed = report.steps?.filter((s: any) => s.passed).length ?? 0;
      const total = report.steps?.length ?? 0;
      setExpandedId(change.publicId);
      alert(
        `Validation ${report.overall_passed ? 'PASSED ✅' : 'FAILED ❌'}\n` +
          `${passed}/${total} steps passed in ${report.runtime} sandbox (isolated=${report.isolated}, ${report.duration_ms}ms).\n\n` +
          'Original source was not modified; the patch was applied only to a disposable sandbox workspace.',
      );
      await refresh();
    } catch (err) {
      alert(`Validation failed to run: ${(err as Error).message}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleValidateAll = async () => {
    const targets = changes.filter(
      (c) => c.decision !== 'rejected' && c.status !== 'validated' && c.projectPublicId,
    );
    if (targets.length === 0) {
      alert('No unvalidated patches found.');
      return;
    }
    setBulkValidating(true);
    let passed = 0;
    let failed = 0;
    try {
      for (const c of targets) {
        try {
          const report = await api.runValidation(c.projectPublicId!, c.publicId);
          if (report.overall_passed) passed += 1;
          else failed += 1;
        } catch {
          failed += 1;
        }
      }
      await refresh();
      alert(`Bulk validation complete: ${passed} passed, ${failed} failed (out of ${targets.length}).`);
    } finally {
      setBulkValidating(false);
    }
  };

  const handleExportReport = () => {
    const blob = new Blob([JSON.stringify({ generated_at: new Date().toISOString(), changes }, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'change-history.json';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div className="min-w-0">
          <h1 className="font-display text-2xl font-semibold text-linear-ink tracking-tight">
            Change History
          </h1>
          <p className="text-linear-inkMuted text-sm">
            Proposed patches, before/after diffs, impact reports, approvals and gVisor validation evidence.
          </p>
        </div>
        <div className="flex gap-2 shrink-0">
          <button onClick={handleRefresh} className="btn-secondary size-sm whitespace-nowrap w-max shrink-0">
            <RefreshCw className="w-4 h-4 mr-1 inline" /> Refresh
          </button>
          <button
            onClick={handleValidateAll}
            disabled={bulkValidating}
            className="btn-primary size-sm whitespace-nowrap w-max shrink-0 disabled:opacity-50"
          >
            {bulkValidating ? 'Validating All…' : 'Validate All'}
          </button>
          <button onClick={handleExportReport} className="btn-primary size-sm whitespace-nowrap w-max shrink-0">
            <Download className="w-4 h-4 mr-1 inline" /> Export Report
          </button>
        </div>
      </div>

      {loading ? (
        <div className="p-8 text-center">
          <p className="text-linear-inkSubtle text-sm">Loading history…</p>
        </div>
      ) : (
        <div className="space-y-3">
          {changes.length > 0 ? (
            changes.map((c) => {
              const raw = c.raw || {};
              const report = raw.validation_report || {};
              const impact = raw.impact_report || {};
              const approval = impact.approval || {};
              const expanded = expandedId === c.publicId;
              const riskScore = raw.risk_score;
              return (
                <Card key={c.id} className="p-4">
                  <div className="flex items-start justify-between gap-4 flex-wrap">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1 flex-wrap">
                        <Badge variant="default">{c.type}</Badge>
                        <Badge
                          variant={c.risk === 'Low' ? 'success' : c.risk === 'Medium' ? 'warning' : 'destructive'}
                        >
                          {c.risk} risk{typeof riskScore === 'number' ? ` · ${riskScore}/100` : ''}
                        </Badge>
                        <Badge
                          variant={
                            c.decision === 'approved'
                              ? 'success'
                              : c.decision === 'rejected' || c.status === 'validation_failed'
                                ? 'destructive'
                                : 'default'
                          }
                        >
                          {c.decision || c.status}
                        </Badge>
                        {raw.approval_required && (
                          <Badge variant="warning">Approval required</Badge>
                        )}
                        {raw.status === 'validated' && <Badge variant="success">Validated</Badge>}
                        {raw.status === 'validation_failed' && (
                          <Badge variant="destructive">Validation failed</Badge>
                        )}
                      </div>
                      <h3 className="text-sm font-medium text-linear-ink mb-1 break-words">
                        {c.description}
                      </h3>
                      <div className="flex items-center gap-3 text-[10px] text-linear-inkSubtle flex-wrap">
                        <span className="flex items-center gap-1">
                          <GitBranch className="w-3 h-3" />
                          {c.branch}
                        </span>
                        <span className="flex items-center gap-1">
                          <c.icon className={`w-3 h-3 ${c.color}`} />
                          {c.approved}
                        </span>
                        <span>{c.tests}</span>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0 flex-wrap">
                      {extractDiffFilePath((c as { diff?: string }).diff) && (
                        <button
                          onClick={() => handleOpenFile((c as { projectId?: string }).projectId || '', extractDiffFilePath((c as { diff?: string }).diff)!)}
                          className="px-2.5 py-1.5 rounded-md text-[11px] font-medium border border-linear-hairline text-linear-ink hover:bg-linear-surface2 transition-colors"
                        >
                          Open Code
                        </button>
                      )}
                      {!c.decision && (
                        <>
                          <button
                            onClick={() => handleDecision(c, 'approved')}
                            disabled={busyId === c.publicId}
                            className="px-2.5 py-1.5 rounded-md text-[11px] font-medium bg-linear-primary text-white hover:bg-linear-primary-hover transition-colors disabled:opacity-50"
                          >
                            Approve
                          </button>
                          <button
                            onClick={() => handleDecision(c, 'rejected')}
                            disabled={busyId === c.publicId}
                            className="px-2.5 py-1.5 rounded-md text-[11px] font-medium border border-linear-hairline text-linear-inkMuted hover:bg-linear-surface2 transition-colors disabled:opacity-50"
                          >
                            Reject
                          </button>
                        </>
                      )}
                      {c.decision !== 'rejected' && c.status !== 'validated' && (
                        <button
                          onClick={() => handleValidate(c)}
                          disabled={busyId === c.publicId || bulkValidating}
                          className="px-2.5 py-1.5 rounded-md text-[11px] font-medium border border-linear-hairline text-linear-ink hover:bg-linear-surface2 transition-colors disabled:opacity-50"
                        >
                          {busyId === c.publicId || bulkValidating ? 'Validating…' : 'Validate'}
                        </button>
                      )}
                      <button
                        onClick={() => setExpandedId(expanded ? null : c.publicId)}
                        className="px-2.5 py-1.5 rounded-md text-[11px] font-medium border border-linear-hairline text-linear-ink hover:bg-linear-surface2 transition-colors flex items-center gap-1"
                      >
                        {expanded ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                        {expanded ? 'Hide details' : 'Details'}
                      </button>
                    </div>
                  </div>

                  {expanded && (
                    <div className="mt-4 pt-4 border-t border-linear-hairline space-y-4">
                      {/* Before / after diff */}
                      <div className="space-y-2">
                        <h4 className="text-[11px] font-semibold uppercase tracking-wider text-linear-inkSubtle">
                          Before / After Diff ({raw.changes?.length || 0} file change(s))
                        </h4>
                        {Array.isArray(raw.changes) && raw.changes.length > 0 && (
                          <div className="flex flex-wrap gap-1.5">
                            {raw.changes.map((ch: any) => (
                              <span
                                key={ch.path}
                                className="text-[10px] font-mono px-2 py-0.5 rounded border border-linear-hairline text-linear-inkMuted"
                              >
                                {ch.change_type || 'modify'}: {ch.path}
                              </span>
                            ))}
                          </div>
                        )}
                        <pre className="p-3 rounded-md bg-linear-surface2 border border-linear-hairline font-mono text-[11px] text-linear-inkMuted whitespace-pre-wrap break-words max-h-72 overflow-auto">
                          {raw.diff || '(no diff stored for legacy patch)'}
                        </pre>
                      </div>

                      {/* 9-element impact report */}
                      <div className="space-y-2">
                        <h4 className="text-[11px] font-semibold uppercase tracking-wider text-linear-inkSubtle">
                          Impact Report (9 required elements)
                        </h4>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                          <KeyValue label="1. Change description" value={impact.change_description || raw.description} />
                          <KeyValue label="Transformation" value={impact.transformation_type} />
                          <KeyValue label="6. Potential breaking changes" value={(impact.potential_breaking_changes || []).join('\n')} />
                          <KeyValue label="7. Risk score" value={typeof impact.risk_score === 'number' ? `${impact.risk_score} (${impact.risk_classification})` : null} />
                          <KeyValue label="8. Required tests" value={(impact.required_tests || []).join('\n')} />
                          <KeyValue label="9. Approval requirements" value={[...(approval.reasons || []), ...(approval.always_approve_tags?.length ? [`Always-approve tags: ${approval.always_approve_tags.join(', ')}`] : [])].join('\n')} />
                        </div>
                        {impact.original_implementation !== null && impact.original_implementation !== undefined && (
                          <details className="p-2.5 rounded-md bg-linear-surface1 border border-linear-hairline/60">
                            <summary className="text-[11px] font-medium text-linear-ink cursor-pointer">
                              2. Original implementation
                            </summary>
                            <pre className="mt-2 p-2 rounded bg-linear-surface2 font-mono text-[10px] text-linear-inkMuted whitespace-pre-wrap break-words max-h-60 overflow-auto">
                              {impact.original_implementation}
                            </pre>
                          </details>
                        )}
                        {impact.proposed_implementation !== null && impact.proposed_implementation !== undefined && (
                          <details className="p-2.5 rounded-md bg-linear-surface1 border border-linear-hairline/60">
                            <summary className="text-[11px] font-medium text-linear-ink cursor-pointer">
                              3. Proposed implementation
                            </summary>
                            <pre className="mt-2 p-2 rounded bg-linear-surface2 font-mono text-[10px] text-linear-inkMuted whitespace-pre-wrap break-words max-h-60 overflow-auto">
                              {impact.proposed_implementation}
                            </pre>
                          </details>
                        )}
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                          <KeyValue
                            label="4. Affected components"
                            value={JSON.stringify(impact.affected_components || raw.affected_components || [], null, 2)}
                          />
                          <KeyValue
                            label="5. Dependencies (certain / inferred)"
                            value={
                              impact.dependencies
                                ? JSON.stringify(impact.dependencies, null, 2)
                                : (impact.risk_factors ? '' : '')
                            }
                          />
                        </div>
                        {Array.isArray(raw.affected_components) && raw.affected_components.length > 0 && (
                          <div className="flex flex-wrap gap-1.5">
                            {raw.affected_components.map((component: any, i: number) => (
                              <span
                                key={i}
                                className="text-[10px] font-mono px-2 py-0.5 rounded bg-linear-surface1 border border-linear-hairline text-linear-inkMuted"
                              >
                                {typeof component === 'string' ? component : JSON.stringify(component)}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>

                      <RiskFactors factors={raw.risk_factors || impact.risk?.factors} />

                      {/* Characterization tests */}
                      {raw.characterization_tests && raw.characterization_tests.generated && (
                        <div className="p-2.5 rounded-md bg-linear-surface1 border border-linear-hairline/60">
                          <p className="text-[11px] font-medium text-linear-ink">
                            Generated characterization tests
                          </p>
                          <p className="text-[10px] text-linear-inkSubtle mt-0.5">
                            {raw.characterization_tests.path} · baseline probe runtime{' '}
                            {raw.characterization_tests.baseline_probe?.runtime || 'gvisor'} ·{' '}
                            {raw.characterization_tests.baseline_probe?.modules_probed ?? 0} module(s) probed
                          </p>
                        </div>
                      )}

                      <ValidationSteps report={report} />

                      {report.report && (
                        <details className="p-2.5 rounded-md bg-linear-surface1 border border-linear-hairline/60">
                          <summary className="text-[11px] font-medium text-linear-ink cursor-pointer">
                            Full validation report
                          </summary>
                          <pre className="mt-2 p-2 rounded bg-linear-surface2 font-mono text-[10px] text-linear-inkMuted whitespace-pre-wrap break-words">
                            {report.report}
                          </pre>
                        </details>
                      )}
                    </div>
                  )}
                </Card>
              );
            })
          ) : (
            <div className="p-8 text-center border border-linear-hairline rounded-lg bg-linear-surface1">
              <p className="text-linear-inkSubtle text-sm">
                No change history yet. Create a patch proposal from Optimization Opportunities
                or Dead Wait Detector to see it here.
              </p>
            </div>
          )}
        </div>
      )}
      {openProjectId && (
        <CodeViewerModal
          projectId={openProjectId}
          openFile={openFile}
          loading={fileLoading}
          error={fileError}
          onClose={() => {
            setOpenFile(null);
            setFileError(null);
          }}
        />
      )}
    </div>
  );
}
