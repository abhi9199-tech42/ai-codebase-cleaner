'use client';

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Shield, Play, RefreshCw, CheckCircle, XCircle } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

interface SandboxResult {
  success: boolean;
  returncode: number;
  stdout: string;
  stderr: string;
  duration_ms: number;
  isolated: boolean;
  runtime?: string;
  platform?: string;
  network?: string;
  warning?: string;
}

interface SandboxStatus {
  runtime: string;
  available: boolean;
  isolated: boolean;
  version?: string | null;
  platform?: string | null;
  network?: string;
  rootless?: boolean;
  binary?: string | null;
  reason?: string | null;
  isolation_boundary?: string;
  features?: Record<string, any>;
}

const PIPELINE_STEPS = [
  '1. Create isolated baseline workspace',
  '2. Verify the original baseline (immutable snapshot hashes)',
  '3. Apply proposed patch to disposable gVisor workspace only',
  '4. Run syntax checks (compileall)',
  '5. Run static analysis (AST parse in sandbox)',
  '6. Run unit tests (existing or generated characterization tests)',
  '7. Run integration tests where available',
  '8. Run build checks (pyproject/setup/requirements)',
  '9. Compare behaviour against baseline (import/signature probe)',
  '10. Run repeated tests for timing-sensitive changes (up to 50x)',
  '11. Execute benchmarks where available',
  '12. Generate and persist validation report',
];

export default function Sandbox() {
  const [projectId, setProjectId] = useState<string | null>(null);
  const [projectName, setProjectName] = useState<string>('—');
  const [projectPath, setProjectPath] = useState<string>('');
  const [health, setHealth] = useState<any>(null);
  const [sandboxStatus, setSandboxStatus] = useState<SandboxStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<SandboxResult | null>(null);
  const [command, setCommand] = useState<string>('');

  const loadStatus = async () => {
    try {
      const status = await api.getSandboxStatus();
      setSandboxStatus(status);
    } catch {
      setSandboxStatus(null);
    }
  };

  useEffect(() => {
    api
      .getProjects()
      .then((list: any) => {
        const projects = list.projects || list || [];
        if (projects[0]) {
          setProjectId(projects[0].public_id);
          setProjectName(projects[0].name);
          setProjectPath(projects[0].local_path || '');
          return api.getProject(projects[0].public_id).catch(() => null);
        }
        return null;
      })
      .then((detail: any) => {
        if (detail?.local_path) setProjectPath(detail.local_path);
      })
      .catch(() => {});

    api
      .health()
      .then((h) => setHealth(h))
      .catch(() => setHealth(null));
    loadStatus().finally(() => setLoading(false));
  }, []);

  const handleRunSandbox = async () => {
    if (!projectId) return;
    const cmd = ['/bin/sh', '-c', 'pwd; ls -la; python3 --version'];
    setCommand(cmd.join(' '));
    setRunning(true);
    try {
      const res: SandboxResult = await api.sandboxRun({
        command: cmd,
        project_id: projectId,
        require_isolated: true,
      });
      setResult(res);
      await loadStatus();
    } catch (err) {
      alert(`Sandbox run failed: ${(err as Error).message}`);
    } finally {
      setRunning(false);
    }
  };

  const handleVerify = async () => {
    if (!projectId) return;
    try {
      const res = await api.verifySnapshot(projectId);
      alert(res.intact ? 'Snapshot integrity verified ✅' : 'Snapshot integrity FAILED ❌');
    } catch (err) {
      alert(`Verify failed: ${(err as Error).message}`);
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
              Import a Python project first to use sandbox validation.
            </p>
          </CardContent>
        </Card>
      )}

      {projectId && !loading && (
        <>
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div className="min-w-0">
              <h1 className="font-display text-2xl font-semibold text-linear-ink tracking-tight">
                Sandbox Validation
              </h1>
              <p className="text-linear-inkMuted text-sm">
                gVisor isolation status, sandboxed execution output, and 12-step validation evidence for{' '}
                <span className="font-mono">{projectName}</span>.
              </p>
            </div>
            <div className="flex gap-2 shrink-0 flex-wrap">
              <button
                onClick={handleRunSandbox}
                disabled={running || !sandboxStatus?.isolated}
                className={`btn-secondary size-sm whitespace-nowrap w-max shrink-0 ${
                  running || !sandboxStatus?.isolated ? 'opacity-50 cursor-not-allowed' : ''
                }`}
              >
                {running ? (
                  <RefreshCw className="w-4 h-4 mr-1 inline animate-spin" />
                ) : (
                  <Play className="w-4 h-4 mr-1 inline" />
                )}
                {running ? 'Running in gVisor…' : 'Run in Sandbox'}
              </button>
              <button
                onClick={handleVerify}
                className="btn-secondary size-sm whitespace-nowrap w-max shrink-0"
              >
                <Shield className="w-4 h-4 mr-1 inline" /> Verify Snapshot
              </button>
            </div>
          </div>

          <Card className="p-6">
            <CardHeader className="pb-4 border-b border-linear-hairline">
              <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                Backend &amp; Isolation Status
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-4">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="p-4 rounded-md bg-linear-surface1 border border-linear-hairline">
                  <p className="text-[10px] text-linear-inkSubtle uppercase tracking-wider font-medium mb-1">
                    Backend
                  </p>
                  <div className="flex items-center gap-2">
                    <span
                      className={`w-2 h-2 rounded-full ${
                        health ? 'bg-linear-success' : 'bg-linear-inkSubtle'
                      }`}
                    ></span>
                    <span className="text-sm font-medium text-linear-ink">
                      {health ? 'Online' : 'Offline'}
                    </span>
                  </div>
                  <p className="text-[10px] text-linear-inkSubtle mt-1">
                    {health
                      ? `v${health.version || '1.0.0'} · ${health.environment || 'development'} · API ${health.api_version || 'v1'}`
                      : 'Backend not reachable at http://localhost:8000'}
                  </p>
                </div>
                <div className="p-4 rounded-md bg-linear-surface1 border border-linear-hairline">
                  <p className="text-[10px] text-linear-inkSubtle uppercase tracking-wider font-medium mb-1">
                    Sandbox Runtime
                  </p>
                  <div className="flex items-center gap-2">
                    {sandboxStatus?.isolated ? (
                      <CheckCircle className="w-4 h-4 text-linear-success" />
                    ) : (
                      <XCircle className="w-4 h-4 text-red-400" />
                    )}
                    <span className="text-sm font-medium text-linear-ink">
                      {sandboxStatus
                        ? sandboxStatus.isolated
                          ? `${sandboxStatus.runtime === 'gvisor' ? 'gVisor' : sandboxStatus.runtime} · isolated`
                          : `${sandboxStatus.runtime} fallback · NOT isolated`
                        : 'Unavailable'}
                    </span>
                  </div>
                  <p className="text-[10px] text-linear-inkSubtle mt-1 leading-relaxed">
                    {sandboxStatus?.version && <>{sandboxStatus.version} · </>}
                    {sandboxStatus?.platform && <>platform {sandboxStatus.platform} · </>}
                    {sandboxStatus?.network && <>network {sandboxStatus.network} · </>}
                    {sandboxStatus?.rootless !== undefined && (
                      <>rootless={String(sandboxStatus.rootless)}</>
                    )}
                  </p>
                  {sandboxStatus?.reason && (
                    <p className="text-[10px] text-amber-400/90 mt-1 leading-relaxed">
                      {sandboxStatus.reason}
                    </p>
                  )}
                  {!sandboxStatus?.isolated && (
                    <p className="text-[10px] text-red-400/90 mt-1 leading-relaxed">
                      Code modification and validation fail closed without gVisor.
                    </p>
                  )}
                </div>
                <div className="p-4 rounded-md bg-linear-surface1 border border-linear-hairline">
                  <p className="text-[10px] text-linear-inkSubtle uppercase tracking-wider font-medium mb-1">
                    Project
                  </p>
                  <span className="text-sm font-medium text-linear-ink">{projectName}</span>
                  <p className="text-[10px] font-mono text-linear-inkSubtle mt-1 break-all">
                    {projectPath || '—'}
                  </p>
                  <p className="text-[10px] text-linear-inkSubtle mt-1">
                    Original source is never modified — sandbox writes go to a disposable overlay.
                  </p>
                </div>
              </div>
            </CardContent>
          </Card>

          {result && (
            <Card className="p-6">
              <CardHeader className="pb-4 border-b border-linear-hairline">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                    Sandbox Run Output
                  </CardTitle>
                  <span
                    className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
                      result.success
                        ? 'border-linear-success text-linear-success'
                        : 'border-red-500/40 text-red-400'
                    }`}
                  >
                    {result.success ? 'SUCCESS' : 'FAILED'} · exit {result.returncode} ·{' '}
                    {result.duration_ms}ms · runtime={result.runtime || 'unknown'} · isolated=
                    {String(result.isolated)} · network={result.network || 'none'}
                  </span>
                </div>
              </CardHeader>
              <CardContent className="pt-4 space-y-3">
                <p className="text-[10px] font-mono text-linear-inkSubtle">$ {command}</p>
                {result.warning && (
                  <p className="text-[10px] text-amber-400/90 leading-relaxed">{result.warning}</p>
                )}
                <pre className="p-3 rounded-md bg-linear-surface2 border border-linear-hairline font-mono text-[11px] text-linear-inkMuted whitespace-pre-wrap break-words max-h-72 overflow-auto">
                  {result.stdout || result.stderr || '(no output)'}
                </pre>
                {result.stdout && result.stderr && (
                  <pre className="p-3 rounded-md bg-linear-surface2 border border-red-500/20 font-mono text-[10px] text-red-400/90 whitespace-pre-wrap break-words max-h-40 overflow-auto">
                    {result.stderr}
                  </pre>
                )}
              </CardContent>
            </Card>
          )}

          <Card className="p-6">
            <CardHeader className="pb-4 border-b border-linear-hairline">
              <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                Validation Pipeline (12 steps · gVisor enforced)
              </CardTitle>
            </CardHeader>
            <CardContent className="pt-4">
              <div className="space-y-3">
                {PIPELINE_STEPS.map((step, i) => (
                  <div
                    key={i}
                    className="flex items-start gap-3 p-2 rounded-md bg-linear-surface1 border border-linear-hairline/50"
                  >
                    <div className="w-5 h-5 rounded-full bg-linear-primary text-white text-[10px] font-bold flex items-center justify-center shrink-0">
                      {i + 1}
                    </div>
                    <span className="text-sm text-linear-ink">{step}</span>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
