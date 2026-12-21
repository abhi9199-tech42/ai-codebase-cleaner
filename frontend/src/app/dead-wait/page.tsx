'use client';

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Clock, AlertTriangle, CheckCircle, RefreshCw } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import { CodeViewerModal } from '@/components/ui/code-viewer-modal';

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
  estimated_delay_ms: number | null;
  proposed_diff: string | null;
  status: string;
}

async function loadFindings(projectId: string): Promise<Finding[]> {
  try {
    const data = await api.getFindings(projectId);
    return (data.findings || data || []).filter(
      (f: any) => f.detection_type === 'dead_wait',
    );
  } catch {
    return [];
  }
}

function classificationLabel(value: string | null): string {
  if (!value) return 'Suspicious';
  return value
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}

export default function DeadWaitDetector() {
  const [projectId, setProjectId] = useState<string | null>(null);
  const [waits, setWaits] = useState<Finding[]>([]);
  const [loading, setLoading] = useState(true);
  const [applying, setApplying] = useState(false);
  const [openFile, setOpenFile] = useState<{ path: string; full_path?: string; content: string } | null>(null);
  const [fileLoading, setFileLoading] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);

  const handleOpenFile = async (fileId: number) => {
    if (!projectId) return;
    setFileLoading(true);
    setFileError(null);
    try {
      const res = await api.getFileContent(projectId, undefined, fileId);
      setOpenFile(res);
    } catch (err) {
      setFileError((err as Error).message);
    } finally {
      setFileLoading(false);
    }
  };

  useEffect(() => {
    api.getProjects()
      .then((list: any) => {
        const projects = list.projects || list || [];
        if (projects[0]) {
          setProjectId(projects[0].public_id);
          return loadFindings(projects[0].public_id);
        }
        return [];
      })
      .then((w) => {
        setWaits(w);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, []);

  const handleRescan = async () => {
    if (!projectId) return;
    try {
      await api.runDetection(projectId);
      const w = await loadFindings(projectId);
      setWaits(w);
    } catch (err) {
      alert(`Re-scan failed: ${(err as Error).message}`);
    }
  };

  const handleApplySafeRemovals = async () => {
    if (!projectId) return;
    const eligible = waits.filter((w) => w.classification === 'provably_dead');
    if (eligible.length === 0) {
      alert('No provably-dead waits are eligible for automatic removal. Suspicious and protective waits require manual approval.');
      return;
    }
    setApplying(true);
    try {
      for (const w of eligible) {
        await api.createPatch({
          project_id: projectId,
          mode: 'A',
          finding_id: w.public_id,
          description: `Remove provably dead wait at file:${w.file_id} line ${w.line_start} (${(w.evidence && w.evidence.call) || 'wait'})`,
        });
      }
      alert(
        `${eligible.length} patch proposal${eligible.length > 1 ? 's' : ''} created. Review and approve from Change History. Original source is not modified until sandbox validation passes.`,
      );
    } catch (err) {
      alert(`Could not create patch proposals: ${(err as Error).message}`);
    } finally {
      setApplying(false);
    }
  };

  return (
    <div className="space-y-6">
      {!projectId && (
        <Card className="p-6 border-linear-hairline bg-linear-surface1">
          <CardHeader className="pb-4">
            <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
              No project imported
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-linear-inkSubtle text-sm">
              Import a Python project first to view dead-wait detection results.
            </p>
          </CardContent>
        </Card>
      )}

      {projectId && !loading && (
        <>
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div className="min-w-0">
              <h1 className="font-display text-2xl font-semibold text-linear-ink tracking-tight">
                Dead Wait Detector
              </h1>
              <p className="text-linear-inkMuted text-sm">
                Identifies unnecessary waiting, redundant execution, and no-value statements.
              </p>
            </div>
            <div className="flex gap-2 shrink-0 flex-wrap">
              <button
                onClick={handleRescan}
                className="btn-secondary size-sm whitespace-nowrap w-max shrink-0"
              >
                <RefreshCw className="w-4 h-4 mr-1 inline" /> Re-scan
              </button>
              <button
                onClick={handleApplySafeRemovals}
                disabled={applying}
                className={`btn-primary size-sm whitespace-nowrap w-max shrink-0 ${
                  applying ? 'opacity-50 cursor-not-allowed' : ''
                }`}
              >
                {applying ? 'Creating…' : 'Apply Safe Removals'}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 space-y-3">
              {waits.length > 0 ? (
                waits.map((w) => (
                  <Card key={w.public_id} className="p-4">
                    <div className="flex items-start justify-between gap-3 mb-2">
                      <div className="flex-1">
                        <div className="flex items-center gap-1.5 mb-1">
                          <Badge variant="default">{classificationLabel(w.classification)}</Badge>
                          <Badge variant="default">
                            {w.evidence?.call || w.detection_type}
                          </Badge>
                        </div>
                        <p className="text-[10px] font-mono text-linear-inkSubtle">
                          file:{w.file_id}:{w.line_start}
                        </p>
                        <p className="text-sm text-linear-ink mt-1">
                          {w.explanation}
                        </p>
                      </div>
                      <div className="text-right flex flex-col items-end gap-1.5">
                        <div>
                          <span className="text-xs font-mono font-bold text-linear-ink">
                            {w.estimated_delay_ms ? `${w.estimated_delay_ms}ms` : '—'}
                          </span>
                          <p className="text-[9px] text-linear-inkSubtle">estimated</p>
                        </div>
                        {w.file_id !== null && (
                          <button
                            onClick={() => handleOpenFile(w.file_id!)}
                            className="px-2 py-1 rounded border border-linear-hairline text-[10px] font-medium text-linear-ink hover:bg-linear-surface2 transition-colors"
                          >
                            Open Code
                          </button>
                        )}
                      </div>
                    </div>
                    {w.proposed_diff && (
                      <div className="mt-3 p-2 rounded-md bg-linear-surface2 border border-linear-hairline/50">
                        <p className="text-[10px] text-linear-inkSubtle font-mono mb-1">
                          Proposed diff:
                        </p>
                        <p className="text-[9px] text-linear-inkMuted font-mono">
                          {w.proposed_diff}
                        </p>
                      </div>
                    )}
                    <div className="mt-2 flex items-center gap-2">
                      <span className="text-[9px] text-linear-inkSubtle">Validation:</span>
                      <span className="text-[9px] text-linear-inkMuted">
                        Run tests 50x + flakiness gate
                      </span>
                    </div>
                  </Card>
                ))
              ) : (
                <div className="p-8 text-center border border-linear-hairline rounded-lg bg-linear-surface1">
                  <p className="text-linear-inkSubtle text-sm">
                    No dead-wait findings yet. Run detection first.
                  </p>
                </div>
              )}
            </div>

            <Card className="lg:col-span-1 p-5">
              <CardHeader className="pb-3 border-b border-linear-hairline">
                <CardTitle className="text-xs font-semibold text-linear-ink uppercase tracking-wider">
                  Wait Classification
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-3">
                  {[
                    {
                      label: 'Provably dead',
                      desc: 'Sufficient evidence that wait has no required purpose. Eligible for automatic removal.',
                      color: 'text-linear-success',
                    },
                    {
                      label: 'Suspicious',
                      desc: 'Appears unnecessary but purpose cannot be established. Requires approval.',
                      color: 'text-linear-inkMuted',
                    },
                    {
                      label: 'Protective',
                      desc: 'May protect against race conditions or external requirements. Never auto-remove.',
                      color: 'text-linear-inkSubtle',
                    },
                  ].map((c) => (
                    <div key={c.label} className="flex items-start gap-2">
                      <span className={`w-2 h-2 rounded-full shrink-0 ${c.color}`}></span>
                      <div>
                        <p className="text-xs font-medium text-linear-ink">{c.label}</p>
                        <p className="text-[9px] text-linear-inkSubtle leading-relaxed">
                          {c.desc}
                        </p>
                      </div>
                    </div>
                  ))}
                  <div className="pt-3 border-t border-linear-hairline/50">
                    <p className="text-[9px] text-linear-inkSubtle leading-relaxed">
                      <strong>Flakiness gate:</strong> After removing a wait, tests are repeated up
                      to 50 times. Any new flakiness rejects the change.
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>
        </>
      )}
      {projectId && (
        <CodeViewerModal
          projectId={projectId}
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
