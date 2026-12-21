'use client';

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import {
  Activity,
  GitGraph,
  Zap,
  Clock,
  Share2,
  Shield,
  History,
  LayoutDashboard,
  AlertCircle,
  CheckCircle,
  TrendingUp,
  RefreshCw,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

interface Stat {
  title: string;
  value: string | number;
  icon: any;
  subtitle: string;
}

interface Opportunity {
  id: string | number;
  title: string;
  benefit: string;
  confidence: string;
  risk: string;
  type: string;
}

interface DeadWait {
  file: string;
  line: number;
  type: string;
  classification: string;
  estimatedDelay: string | null;
}

async function loadDashboardData() {
  let projects: any[] = [];
  try {
    const list = await api.getProjects();
    projects = list.projects || list || [];
  } catch {
    projects = [];
  }

  const project = projects[0];
  let stats: Stat[] = [];
  let opportunities: Opportunity[] = [];
  let deadWaits: DeadWait[] = [];

  let projectId: string | null = null;

  if (project) {
    projectId = project.public_id;
    stats = [
      {
        title: 'Project Name',
        value: project.name,
        icon: LayoutDashboard,
        subtitle: `${project.framework || 'Python'} · ${project.source_type || 'local'}`,
      },
      {
        title: 'Total Files',
        value: project.total_files ?? 0,
        icon: Activity,
        subtitle: 'Files scanned during import',
      },
      {
        title: 'Total Functions',
        value: project.total_functions ?? 0,
        icon: Zap,
        subtitle: 'Functions discovered by AST parser',
      },
      {
        title: 'Total Endpoints',
        value: project.total_endpoints ?? 0,
        icon: Share2,
        subtitle: 'FastAPI / Flask / Django routes detected',
      },
      {
        title: 'Framework',
        value: project.framework ?? '—',
        icon: Shield,
        subtitle: 'Auto-detected framework',
      },
      {
        title: 'Analysis Status',
        value: project.status ?? '—',
        icon: project.status === 'analyzed' ? CheckCircle : AlertCircle,
        subtitle: `Imported ${project.created_at ? new Date(project.created_at).toLocaleDateString() : '—'}`,
      },
    ];

    try {
      const findings = await api.getFindings(project.public_id);
      const items = findings.findings || findings || [];

      opportunities = items
        .filter((f: any) => f.detection_type === 'dead_code')
        .map((f: any) => ({
          id: f.public_id || f.id,
          title: f.explanation || 'Dead code detected',
          benefit: f.confidence === 'high' ? 'High' : f.confidence === 'medium' ? 'Medium' : 'Low',
          confidence: f.confidence
            ? f.confidence.charAt(0).toUpperCase() + f.confidence.slice(1)
            : '—',
          risk: 'Low',
          type: 'Dead code removal',
        }));

      deadWaits = items
        .filter((f: any) => f.detection_type === 'dead_wait')
        .map((f: any) => ({
          file: f.file_id ? `file:${f.file_id}` : 'unknown',
          line: f.line_start ?? 0,
          type: (f.evidence && f.evidence.call) || 'wait call',
          classification: f.classification
            ? f.classification
                .split('_')
                .map((w: string) => w.charAt(0).toUpperCase() + w.slice(1))
                .join(' ')
            : 'Suspicious',
          estimatedDelay: f.estimated_delay_ms ? `${f.estimated_delay_ms}ms` : null,
        }));
    } catch {
      opportunities = [];
      deadWaits = [];
    }
  }

  return { stats, opportunities, deadWaits, hasProject: !!project, projectId };
}

export default function Dashboard() {
  const [data, setData] = useState<{
    stats: Stat[];
    opportunities: Opportunity[];
    deadWaits: DeadWait[];
    hasProject: boolean;
    projectId: string | null;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [reanalyzing, setReanalyzing] = useState(false);
  const [importPath, setImportPath] = useState('');
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [connectionMessage, setConnectionMessage] = useState<string>('Checking backend…');

  useEffect(() => {
    // Check backend connectivity
    api.health()
      .then(() => {
        setBackendOnline(true);
        setConnectionMessage('✓ Backend online at http://localhost:8000');
      })
      .catch(() => {
        setBackendOnline(false);
        setConnectionMessage('✗ Backend not reachable — start it: uvicorn app.main:app --reload');
      });

    loadDashboardData().then((d) => {
      setData(d);
      setLoading(false);
      if (window.location.hash === '#import-card') {
        requestAnimationFrame(() => {
          const el = document.getElementById('import-card');
          el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
          document.getElementById('import-path')?.focus();
        });
      }
    });
  }, []);

  const handleImportPathChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setImportPath(e.target.value.trim());
    setImportError(null);
  };

  const handleImport = async () => {
    if (!importPath) {
      setImportError('Please enter a project path');
      return;
    }
    if (!backendOnline) {
      setImportError('Backend is not running. Start it with: uvicorn app.main:app --reload');
      return;
    }
    setImporting(true);
    setImportError(null);
    try {
      await api.importProject({
        source_type: 'local',
        name:
          importPath.replace(/\/+$/, '').split('/').pop() || 'imported-project',
        local_path: importPath,
      });
      window.location.reload();
    } catch (err) {
      setImportError(`Import failed: ${(err as Error).message}`);
      setImporting(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-8 p-8">
        <div className="flex items-center gap-4 animate-pulse">
          <div className="h-8 w-32 rounded bg-linear-surface2" />
          <div className="h-8 w-48 rounded bg-linear-surface2" />
        </div>
        <p className="text-linear-inkSubtle text-sm">Loading project data…</p>
      </div>
    );
  }

  const { stats, opportunities, deadWaits, hasProject, projectId } = data!;

  const focusImport = () => {
    const el = document.getElementById('import-card');
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    document.getElementById('import-path')?.focus();
  };

  const handleReanalyze = async () => {
    if (!projectId) return;
    setReanalyzing(true);
    try {
      await api.runDetection(projectId);
      window.location.reload();
    } catch (err) {
      alert(`Re-analyze failed: ${(err as Error).message}`);
      setReanalyzing(false);
    }
  };

  const exportReport = () => {
    const report = {
      generated_at: new Date().toISOString(),
      project: stats,
      opportunities,
      dead_waits: deadWaits,
    };
    const blob = new Blob([JSON.stringify(report, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'optimization-report.json';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-8">
      {!hasProject && (
        <Card id="import-card" className="p-6 border-linear-hairline bg-linear-surface1">
          <CardHeader className="pb-4">
            <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
              No project imported yet
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                {backendOnline === true ? (
                  <Wifi className="w-3 h-3 text-linear-success" />
                ) : (
                  <WifiOff className="w-3 h-3 text-linear-inkSubtle" />
                )}
                <span
                  className={`text-[10px] ${
                    backendOnline === true ? 'text-linear-success' : 'text-linear-inkSubtle'
                  }`}
                >
                  {connectionMessage}
                </span>
              </div>
              <p className="text-linear-inkSubtle text-sm">
                Import a Python project to see analysis results. Make sure the backend is running at
                <code className="font-mono text-xs bg-linear-surface2 px-2 py-1 rounded">
                  http://localhost:8000
                </code>
              </p>
              <div className="flex gap-2">
                <input
                  id="import-path"
                  type="text"
                  value={importPath}
                  onChange={handleImportPathChange}
                  placeholder="/absolute/path/to/your/python/project"
                  aria-label="Project path to import"
                  className="flex-1 input px-3 py-2 text-sm"
                  disabled={importing}
                />
                <button
                  onClick={handleImport}
                  disabled={importing || !importPath || !backendOnline}
                  aria-label="Import project"
                  aria-describedby={importing ? 'import-status' : undefined}
                  aria-disabled={importing || !importPath || !backendOnline}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      handleImport();
                    }
                  }}
                  className={`btn-primary px-4 py-2 text-sm flex items-center gap-2 ${
                    importing || !backendOnline ? 'opacity-50 cursor-not-allowed' : ''
                  }`}
                >
                  {importing ? (
                    <span className="flex items-center gap-2 animate-spin">
                      <RefreshCw className="w-4 h-4" />
                      Importing…
                    </span>
                  ) : (
                    <span className="flex items-center gap-2">
                      <RefreshCw className="w-4 h-4" />
                      Import
                    </span>
                  )}
                </button>
              </div>
              {importing && (
                <span id="import-status" className="sr-only">
                  Importing project, please wait…
                </span>
              )}
              {importError && (
                <p className="text-[10px] text-linear-inkSubtle">
                  {importError}
                </p>
              )}
              <p className="text-[10px] text-linear-inkSubtle">
                The original source is never modified — it is copied to isolated storage for analysis.
              </p>
            </div>
          </CardContent>
        </Card>
      )}

      {hasProject && (
        <>
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <h1 className="font-display text-2xl font-semibold text-linear-ink tracking-tight">
                Project Overview
              </h1>
              <p className="text-linear-inkMuted text-sm">
                AI Codebase Cleaner · Python · FastAPI · Django
              </p>
            </div>
            <div className="flex gap-2">
              <button
                onClick={handleReanalyze}
                disabled={reanalyzing}
                className={`btn-primary ${reanalyzing ? 'opacity-60 cursor-not-allowed' : ''}`}
              >
                <span className="flex items-center gap-2">
                  <RefreshCw className={`w-4 h-4 ${reanalyzing ? 'animate-spin' : ''}`} />
                  {reanalyzing ? 'Re-analyzing…' : 'Re-analyze'}
                </span>
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-4">
            {stats.map((stat) => (
              <Card key={stat.title} className="p-4">
                <CardHeader className="pb-2">
                  <CardTitle className="text-xs font-medium text-linear-inkSubtle uppercase tracking-wider">
                    {stat.title}
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="flex items-end gap-1 mb-1">
                    <span className="font-display text-lg font-semibold text-linear-ink">
                      {stat.value}
                    </span>
                  </div>
                  <p className="text-[10px] text-linear-inkSubtle">{stat.subtitle}</p>
                  <div className="mt-3 h-[3px] w-full bg-linear-hairline rounded-full overflow-hidden">
                    <div
                      className="h-full bg-linear-primary rounded-full"
                      style={{
                        width:
                          stat.title === 'Overall Quality Score' ? '72%' : '100%',
                      }}
                    />
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            <Card className="col-span-1 lg:col-span-2 p-0">
              <CardHeader className="px-6 pb-4">
                <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                  Optimization Opportunities
                </CardTitle>
              </CardHeader>
              <CardContent className="p-0">
                <div className="divide-y border-b border-linear-hairline">
                  {opportunities.length > 0 ? (
                    opportunities.map((opp) => (
                      <div
                        key={opp.id}
                        className="p-4 flex items-center justify-between"
                      >
                        <div className="flex-1">
                          <p className="text-sm text-linear-ink font-medium">
                            {opp.title}
                          </p>
                          <div className="flex items-center gap-2 mt-1">
                            <Badge variant="default">{opp.type}</Badge>
                            <Badge variant="default">{opp.confidence}</Badge>
                          </div>
                        </div>
                        <div className="text-right">
                          <p className="text-sm text-linear-ink font-medium">
                            {opp.benefit} benefit
                          </p>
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
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="p-8 text-center">
                      <p className="text-linear-inkSubtle text-sm">
                        No dead-code findings yet. Run detection from the Graph page.
                      </p>
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>

            <Card className="col-span-1 lg:col-span-1 p-0">
              <CardHeader className="px-4 pb-3">
                <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                  Dead Wait Detector
                </CardTitle>
              </CardHeader>
              <CardContent className="p-0">
                <div className="p-4 space-y-3">
                  {deadWaits.length > 0 ? (
                    deadWaits.map((dw) => (
                      <div
                        key={`${dw.file}:${dw.line}`}
                        className="p-3 rounded-md bg-linear-surface1 border border-linear-hairline"
                      >
                        <p className="text-xs text-linear-inkMuted font-mono">
                          {dw.file}:{dw.line}
                        </p>
                        <p className="text-[10px] text-linear-inkSubtle mt-1">
                          {dw.type}
                        </p>
                        <div className="flex items-center gap-2 mt-2">
                          <Badge
                            variant={
                              dw.classification === 'Provably dead'
                                ? 'success'
                                : dw.classification === 'Suspicious'
                                  ? 'warning'
                                  : 'default'
                            }
                          >
                            {dw.classification}
                          </Badge>
                          <span className="text-[10px] text-linear-inkSubtle">
                            {dw.estimatedDelay || '—'}
                          </span>
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="p-4 text-center">
                      <p className="text-linear-inkSubtle text-sm">
                        No dead-wait findings yet.
                      </p>
                    </div>
                  )}
                  <div className="pt-3 border-t border-linear-hairline/50">
                    <button
                      onClick={() => {
                        window.location.href = '/dead-wait';
                      }}
                      className="w-full py-2 text-[10px] font-medium text-linear-primary hover:text-linear-primary-hover transition-colors"
                    >
                      View all dead waits →
                    </button>
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>

          <Card className="p-6">
            <CardHeader className="pb-4">
              <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                Quick Actions
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                {[
                  {
                    label: 'Analyze New Project',
                    icon: LayoutDashboard,
                    color: 'text-linear-primary',
                  },
                  {
                    label: 'View Architecture Graph',
                    icon: GitGraph,
                    color: 'text-linear-inkMuted',
                  },
                  {
                    label: 'Review Sandbox Results',
                    icon: Shield,
                    color: 'text-linear-inkMuted',
                  },
                  {
                    label: 'Export Optimization Report',
                    icon: History,
                    color: 'text-linear-inkMuted',
                  },
                ].map((action) => (
                  <div
                    key={action.label}
                    role="button"
                    tabIndex={0}
                    className="p-3 rounded-md border border-linear-hairline bg-linear-surface1 hover:bg-linear-surface2 transition-colors cursor-pointer"
                    onClick={() => {
                      if (action.label === 'Analyze New Project') focusImport();
                      else if (action.label === 'View Architecture Graph')
                        (window.location.href = '/graph');
                      else if (action.label === 'Review Sandbox Results')
                        (window.location.href = '/sandbox');
                      else if (action.label === 'Export Optimization Report') exportReport();
                    }}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        (e.currentTarget as HTMLElement).click();
                      }
                    }}
                  >
                    <div className={`w-8 h-8 rounded-md bg-linear-surface2 flex items-center justify-center mb-2 ${action.color}`}>
                      <action.icon className="w-4 h-4" />
                    </div>
                    <p className="text-xs font-medium text-linear-ink">
                      {action.label}
                    </p>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          <Card id="import-card" className="p-6 border-linear-hairline bg-linear-surface1">
            <CardHeader className="pb-4">
              <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                Import Another Project
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-linear-inkSubtle text-sm mb-3">
                Enter the absolute path to a Python project (FastAPI, Flask, or Django).
              </p>
              <div className="flex gap-2">
                <input
                  id="import-path"
                  type="text"
                  value={importPath}
                  onChange={handleImportPathChange}
                  placeholder="/absolute/path/to/your/python/project"
                  aria-label="Project path to import"
                  className="flex-1 input px-3 py-2 text-sm"
                  disabled={importing}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      handleImport();
                    }
                  }}
                />
                <button
                  onClick={handleImport}
                  disabled={importing || !importPath || !backendOnline}
                  className={`btn-primary px-4 py-2 text-sm flex items-center gap-2 whitespace-nowrap w-max shrink-0 ${
                    importing || !backendOnline ? 'opacity-50 cursor-not-allowed' : ''
                  }`}
                >
                  {importing ? (
                    <span className="flex items-center gap-2">
                      <RefreshCw className="w-4 h-4 animate-spin" />
                      Importing…
                    </span>
                  ) : (
                    <span className="flex items-center gap-2">
                      <RefreshCw className="w-4 h-4" />
                      Import
                    </span>
                  )}
                </button>
              </div>
              {importError && (
                <p className="text-[10px] text-linear-inkSubtle mt-2">{importError}</p>
              )}
              <p className="text-[10px] text-linear-inkSubtle mt-2">
                The original source is never modified — it is copied to isolated storage for analysis.
              </p>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
