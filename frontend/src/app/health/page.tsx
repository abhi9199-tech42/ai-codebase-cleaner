'use client';

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Activity, Zap, Shield, TrendingUp, AlertCircle, RefreshCw } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

interface ScoreParam {
  name: string;
  score: number | null;
  icon: any;
  color: string;
  description: string;
  findings: string[];
}

interface ScoreResult {
  component_type: string;
  component_id: number;
  endpoint_health: number | null;
  code_similarity: number | null;
  execution_flexibility: number | null;
  code_efficiency: number | null;
  weights: Record<string, number>;
  evidence_missing: Record<string, boolean>;
  overall_score: number | null;
  calculated_at: string;
}

async function loadScores(projectId: string, projectInternalId: number): Promise<ScoreResult | null> {
  try {
    return await api.computeScore(projectId, 'project', projectInternalId);
  } catch {
    return null;
  }
}

const PARAM_META: Record<string, { icon: any; color: string; description: string }> = {
  endpoint_health: {
    icon: Activity,
    color: 'text-linear-primary',
    description:
      'Analyzes cyclomatic complexity, dependency coupling, database query patterns, network requests, and error handling.',
  },
  code_similarity: {
    icon: Zap,
    color: 'text-linear-inkMuted',
    description:
      'Detects duplicate functions, similar algorithms, repeated business logic, and duplicate API operations.',
  },
  execution_flexibility: {
    icon: Shield,
    color: 'text-linear-inkSubtle',
    description:
      'Measures dependency coupling, module independence, circular dependencies, shared state, and side effects.',
  },
  code_efficiency: {
    icon: TrendingUp,
    color: 'text-linear-success',
    description:
      'Identifies dead code, unused imports, unnecessary variables, redundant conditions, and dead waits.',
  },
};

export default function CodeHealth() {
  const [projectId, setProjectId] = useState<string | null>(null);
  const [score, setScore] = useState<ScoreResult | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getProjects()
      .then((list: any) => {
        const projects = list.projects || list || [];
        if (projects[0]) {
          setProjectId(projects[0].public_id);
          return loadScores(projects[0].public_id, projects[0].id);
        }
        return null;
      })
      .then((s) => {
        setScore(s);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, []);

  const missing = score?.evidence_missing || {};

  const parameters: ScoreParam[] = [
    'endpoint_health',
    'code_similarity',
    'execution_flexibility',
    'code_efficiency',
  ].map((key) => {
    const meta = PARAM_META[key];
    const rawValue = score?.[key as keyof ScoreResult];
    const value = typeof rawValue === 'number' ? rawValue : null;
    const isMissing = missing[key];
    return {
      name: key
        .split('_')
        .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
        .join(' '),
      score: isMissing ? null : value,
      icon: meta.icon,
      color: meta.color,
      description: meta.description,
      findings: isMissing
        ? ['Scoring evidence not yet available — run detection and graph analysis first.']
        : [],
    };
  });

  const overallScore =
    typeof score?.overall_score === 'number'
      ? Math.round(score.overall_score)
      : null;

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
              Import a Python project first to view code health scores.
            </p>
          </CardContent>
        </Card>
      )}

      {projectId && !loading && (
        <>
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <h1 className="font-display text-2xl font-semibold text-linear-ink tracking-tight">
                Code Health
              </h1>
              <p className="text-linear-inkMuted text-sm">
                Four independent scores between 0 and 100. Higher always means better code health.
                {overallScore === null && (
                  <span className="text-linear-inkSubtle ml-2">
                    (overall unavailable — some evidence missing)
                  </span>
                )}
              </p>
            </div>
            <div className="flex items-end gap-4">
              <button
                onClick={() => window.location.reload()}
                className="btn-secondary"
              >
                <RefreshCw className="w-4 h-4 mr-1" /> Refresh
              </button>
              <div className="text-right">
                <span className={overallScore === null ? 'font-display text-3xl font-semibold text-linear-inkSubtle' : 'font-display text-3xl font-semibold text-linear-ink'}>
                  {overallScore === null ? '—' : `${overallScore}/100`}
                </span>
                <p className="text-[10px] text-linear-inkSubtle">Overall Quality Score</p>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {parameters.map((param) => {
              const showScore = param.score !== null;
              const colorClass =
                showScore && param.score! >= 80
                  ? 'text-linear-success'
                  : showScore && param.score! >= 60
                    ? 'text-linear-inkMuted'
                    : 'text-linear-inkSubtle';
              return (
                <Card key={param.name} className="p-4">
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-2">
                      <div className="w-8 h-8 rounded-md bg-linear-surface2 flex items-center justify-center">
                        <param.icon className={`w-4 h-4 ${param.color}`} />
                      </div>
                      <span className="text-sm font-medium text-linear-ink">{param.name}</span>
                    </div>
                    <span
                      className={`font-mono text-sm font-bold ${showScore ? colorClass : 'text-linear-inkSubtle'}`}
                    >
                      {showScore ? param.score : '—'}
                    </span>
                  </div>
                  <div className="h-[6px] w-full bg-linear-hairline rounded-full overflow-hidden mb-2">
                    <div
                      className="h-full bg-linear-primary rounded-full"
                      style={{ width: `${showScore ? param.score : 0}%` }}
                    />
                  </div>
                  <p className="text-[10px] text-linear-inkSubtle leading-relaxed">
                    {param.description}
                  </p>
                  {!showScore && (
                    <div className="mt-3 p-2 rounded-md bg-linear-surface1 border border-linear-hairline/50">
                      <p className="text-[9px] text-linear-inkSubtle font-mono">
                        Evidence missing — score unavailable
                      </p>
                    </div>
                  )}
                  {showScore && (
                    <div className="mt-3 space-y-1">
                      {param.findings.map((f, i) => (
                        <div key={i} className="flex items-start gap-1.5">
                          <span className="text-[9px] text-linear-inkSubtle">•</span>
                          <span className="text-[10px] text-linear-inkSubtle">{f}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </Card>
              );
            })}
          </div>

          <Card className="p-6">
            <CardHeader className="pb-4 border-b border-linear-hairline">
              <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                Score Breakdown
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {parameters.map((param, i) => (
                  <div
                    key={i}
                    className="flex items-center justify-between py-2 border-b border-linear-hairline/50 last:border-0"
                  >
                    <span className="text-sm text-linear-ink">{param.name}</span>
                    <span className="text-sm font-mono font-bold text-linear-ink">
                      {param.score ?? '—'}
                    </span>
                    <span className="text-[10px] text-linear-inkSubtle font-mono">25%</span>
                  </div>
                ))}
                <div className="pt-3 border-t border-linear-hairline flex items-center justify-between">
                  <span className="text-sm font-medium text-linear-ink">Overall Score</span>
                  <span className="text-sm font-bold font-mono text-linear-ink">
                    {overallScore ?? '—'}
                  </span>
                </div>
              </div>
              {overallScore === null && (
                <div className="mt-4 p-3 rounded-md bg-linear-surface1 border border-linear-hairline/50">
                  <p className="text-[10px] text-linear-inkSubtle leading-relaxed">
                    <strong>Missing evidence rule:</strong> The backend never fabricates a perfect
                    score. When detection, graph, or endpoint evidence is unavailable, the score is
                    reported as unavailable (null) rather than silently returning 100.
                  </p>
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
