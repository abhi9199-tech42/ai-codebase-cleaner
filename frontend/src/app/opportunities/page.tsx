'use client';

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Zap, AlertCircle, CheckCircle, Clock, RefreshCw } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

interface Finding {
  id: string | number;
  public_id: string;
  detection_type: string;
  confidence: string;
  classification: string | null;
  explanation: string;
  file_id: number | null;
  line_start: number | null;
  line_end: number | null;
  evidence: any;
  status: string;
}

interface Opportunity {
  id: string;
  findingId: number | null;
  title: string;
  type: string;
  benefit: string;
  confidence: string;
  risk: string;
  status: string;
  icon: any;
  lines: string;
  files: string[];
  classification: string | null;
}

function mapFinding(f: Finding, fileMap: Map<number, string>): Opportunity {
  const isDeadCode = f.detection_type === 'dead_code';
  const isDeadWait = f.detection_type === 'dead_wait';
  return {
    id: String(f.public_id || f.id),
    findingId: f.id !== undefined && f.id !== null ? Number(f.id) : null,
    title: f.explanation || (isDeadCode ? 'Dead code detected' : 'Dead wait detected'),
    type: isDeadCode ? 'Dead code removal' : isDeadWait ? 'Dead wait removal' : 'Micro-fix',
    benefit: f.confidence === 'high' ? 'High' : f.confidence === 'medium' ? 'Medium' : 'Low',
    confidence: f.confidence
      ? f.confidence.charAt(0).toUpperCase() + f.confidence.slice(1)
      : '—',
    risk: 'Medium',
    status:
      f.status === 'reported'
        ? 'Ready to apply'
        : f.status === 'validated'
          ? 'Validation pending'
          : 'Approval required',
    icon: isDeadCode ? Zap : isDeadWait ? Clock : AlertCircle,
    lines: f.line_start ? `line ${f.line_start}` : '—',
    files: f.file_id ? [fileMap.get(f.file_id) || `file:${f.file_id}`] : ['unknown'],
    classification: f.classification,
  };
}

async function loadFindings(projectId: string): Promise<Opportunity[]> {
  try {
    const [data, filesRes] = await Promise.all([
      api.getFindings(projectId),
      api.getFiles(projectId).catch(() => ({ files: [] })),
    ]);
    const fileMap = new Map<number, string>();
    for (const f of (filesRes as any).files || []) {
      if (f.id && f.path) fileMap.set(f.id, f.path);
    }
    const findings: Finding[] = data.findings || data || [];
    return findings.map((f) => mapFinding(f, fileMap));
  } catch {
    return [];
  }
}

export default function OptimizationOpportunities() {
  const [projectId, setProjectId] = useState<string | null>(null);
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [applying, setApplying] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .getProjects()
      .then((list: any) => {
        const projects = list.projects || list || [];
        if (projects[0]) {
          setProjectId(projects[0].public_id);
          return loadFindings(projects[0].public_id);
        }
        return [];
      })
      .then((opps) => {
        setOpportunities(opps);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, []);

  const handleRefresh = async () => {
    if (!projectId) return;
    try {
      await api.runDetection(projectId);
      const opps = await loadFindings(projectId);
      setOpportunities(opps);
      setSelectedId(null);
    } catch (err) {
      alert(`Detection run failed: ${(err as Error).message}`);
    }
  };

  const handleApply = async () => {
    if (!projectId) return;
    const opp = opportunities.find((o) => o.id === selectedId);
    if (!opp) {
      alert('Select an opportunity first.');
      return;
    }
    if (opp.classification === 'needs_human_review') {
      alert('Sleep/wait findings need human review and are never auto-removed.');
      return;
    }
    setApplying(true);
    try {
      const patch = await api.createPatch({
        project_id: projectId,
        mode: 'A',
        finding_id: opp.findingId ?? undefined,
        description: `Resolve finding: ${opp.title} (${opp.files.join(', ')} ${opp.lines})`,
      });
      alert(
        `Patch proposal created: ${patch.public_id}\nStatus: ${patch.status}\nMode: ${patch.mode}\n` +
          `Risk: ${patch.risk_score} (${patch.risk_classification})\n` +
          `Approval required: ${patch.approval_required ? 'yes' : 'no'}\n\n` +
          'Review diff, impact report and validation in Change History. The original source is never modified.',
      );
      setSelectedId(null);
    } catch (err) {
      alert(`Could not create patch proposal: ${(err as Error).message}`);
    } finally {
      setApplying(false);
    }
  };

  return (
    <div className="space-y-6">
      {!projectId && !loading && (
        <Card className="p-6 border-linear-hairline bg-linear-surface1">
          <CardHeader className="pb-4">
            <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
              No project imported
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-linear-inkSubtle text-sm">
              Import a Python project first to view optimization opportunities.
            </p>
          </CardContent>
        </Card>
      )}

      {projectId && !loading && (
        <>
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div className="min-w-0">
              <h1 className="font-display text-2xl font-semibold text-linear-ink tracking-tight">
                Optimization Opportunities
              </h1>
              <p className="text-linear-inkMuted text-sm">
                Ranked suggestions showing expected benefit, confidence, and risk.
              </p>
            </div>
            <div className="flex gap-2 shrink-0">
              <button
                onClick={handleRefresh}
                className="btn-secondary size-sm whitespace-nowrap w-max shrink-0"
              >
                <RefreshCw className="w-4 h-4 mr-1 inline" /> Re-scan
              </button>
              <button
                onClick={handleApply}
                disabled={!selectedId || applying}
                className={`btn-primary size-sm whitespace-nowrap w-max shrink-0 ${
                  !selectedId || applying ? 'opacity-50 cursor-not-allowed' : ''
                }`}
              >
                {applying ? 'Creating…' : 'Apply Selected'}
              </button>
            </div>
          </div>

          <div className="space-y-2">
            {opportunities.length > 0 ? (
              opportunities.map((opp) => {
                const selected = selectedId === opp.id;
                return (
                  <Card
                    key={opp.id}
                    onClick={() => setSelectedId(selected ? null : opp.id)}
                    onKeyDown={(e: React.KeyboardEvent) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setSelectedId(selected ? null : opp.id);
                      }
                    }}
                    role="button"
                    tabIndex={0}
                    aria-pressed={selected}
                    className={`p-4 transition-colors cursor-pointer group ${
                      selected
                        ? 'border-linear-primary bg-linear-surface2 ring-1 ring-linear-primary'
                        : 'hover:bg-linear-surface2'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-1 flex-wrap">
                          <Badge variant="default">{opp.type}</Badge>
                          <Badge variant="default">{opp.confidence} confidence</Badge>
                          {selected && (
                            <Badge variant="success">
                              <CheckCircle className="w-3 h-3 mr-1 inline" /> Selected
                            </Badge>
                          )}
                        </div>
                        <h3 className="text-sm font-medium text-linear-ink mb-1 break-words">
                          {opp.title}
                        </h3>
                        <p className="text-[10px] text-linear-inkSubtle">
                          Files: {opp.files.join(', ')} · {opp.lines}
                        </p>
                        {opp.classification && (
                          <p className="text-[10px] text-linear-inkSubtle mt-1">
                            Classification: {opp.classification}
                          </p>
                        )}
                      </div>
                      <div className="text-right shrink-0">
                        <Badge
                          variant={
                            opp.risk === 'Low'
                              ? 'success'
                              : opp.risk === 'Medium'
                                ? 'warning'
                                : 'destructive'
                          }
                        >
                          {opp.risk} risk
                        </Badge>
                        <p className="text-[10px] font-mono text-linear-inkMuted mt-1">
                          {opp.status}
                        </p>
                        <div className="flex items-end gap-1 mt-2 justify-end">
                          <span className="text-sm font-bold text-linear-ink">{opp.benefit}</span>
                          <span className="text-[10px] text-linear-inkSubtle">benefit</span>
                        </div>
                      </div>
                    </div>
                  </Card>
                );
              })
            ) : (
              <div className="p-8 text-center border border-linear-hairline rounded-lg bg-linear-surface1">
                <p className="text-linear-inkSubtle text-sm">
                  No findings yet. Run detection from this page or the Graph page.
                </p>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
