'use client';

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Share2, AlertTriangle, CheckCircle, Clock, RefreshCw } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api } from '@/lib/api';

interface GraphData {
  node_count: number;
  edge_count: number;
}

export default function DependencyImpact() {
  const [projectId, setProjectId] = useState<string | null>(null);
  const [projectName, setProjectName] = useState<string>('—');
  const [graph, setGraph] = useState<GraphData>({ node_count: 0, edge_count: 0 });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.getProjects()
      .then((list: any) => {
        const projects = list.projects || list || [];
        if (projects[0]) {
          setProjectId(projects[0].public_id);
          setProjectName(projects[0].name);
          return api.getGraph(projects[0].public_id);
        }
        return { node_count: 0, edge_count: 0 };
      })
      .then((g: GraphData) => {
        setGraph(g);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, []);

  const riskScore = Math.min(10, Math.floor((graph.edge_count || 0) / 3));
  const riskLevel = riskScore < 4 ? 'Low' : riskScore < 7 ? 'Medium' : 'High';
  const approvalRequired = riskScore >= 6;

  const affectedComponents = [
    { name: `${projectName} (project)`, type: 'Project', certainty: 'Certain' },
    { name: 'Files scanned', type: 'File', certainty: 'Certain' },
    { name: 'Dependencies', type: 'Dependency', certainty: 'Certain' },
    { name: 'API Endpoints', type: 'API Endpoint', certainty: 'Certain' },
  ];

  const certainDependencies = [
    'Python AST parser',
    'Framework detection (FastAPI/Flask/Django)',
    'Dependency graph edges',
  ];
  const inferredDependencies = [
    'Plugin registry (runtime registration)',
    'Circular dependency risk',
  ];

  const handleRefresh = () => {
    window.location.reload();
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
              Import a Python project first to view dependency impact analysis.
            </p>
          </CardContent>
        </Card>
      )}

      {projectId && !loading && (
        <>
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div>
              <h1 className="font-display text-2xl font-semibold text-linear-ink tracking-tight">
                Dependency Impact
              </h1>
              <p className="text-linear-inkMuted text-sm">
                Visualize affected components and relationship confidence for proposed changes.
              </p>
            </div>
            <div className="flex items-end gap-4 shrink-0">
              <button
                onClick={handleRefresh}
                className="btn-secondary whitespace-nowrap w-max shrink-0"
              >
                <RefreshCw className="w-4 h-4 mr-1 inline" /> Refresh
              </button>
              <div className="text-right flex flex-col items-end gap-1">
                <span
                  className={`font-display text-3xl font-bold leading-none ${
                    riskScore < 4 ? 'text-linear-success' : riskScore < 7 ? 'text-linear-inkMuted' : 'text-linear-inkSubtle'
                  }`}
                >
                  {riskScore}
                </span>
                <Badge
                  variant={
                    riskScore < 4 ? 'success' : riskScore < 7 ? 'warning' : 'destructive'
                  }
                >
                  {riskLevel} risk
                </Badge>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <Card className="lg:col-span-2 p-0">
              <CardHeader className="px-6 pb-4 border-b border-linear-hairline">
                <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                  Proposed Change
                </CardTitle>
              </CardHeader>
              <CardContent className="p-6">
                <p className="text-sm text-linear-ink mb-4">
                  Analyze impact of changes in <span className="font-mono">{projectName}</span>
                </p>
                <div className="space-y-3">
                  <div className="p-3 rounded-md bg-linear-surface1 border border-linear-hairline">
                    <p className="text-[10px] text-linear-inkSubtle uppercase tracking-wider font-medium mb-1">
                      Current State
                    </p>
                    <p className="text-[10px] font-mono text-linear-inkMuted">
                      {graph.node_count} nodes · {graph.edge_count} edges in dependency graph
                    </p>
                  </div>
                  <div className="p-3 rounded-md bg-linear-surface1 border border-linear-hairline border-l-2 border-l-linear-success">
                    <p className="text-[10px] text-linear-success uppercase tracking-wider font-medium mb-1">
                      After Optimization
                    </p>
                    <p className="text-[10px] font-mono text-linear-ink">
                      Dead code removed · dead waits eliminated · graph pruned
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card className="lg:col-span-1 p-6">
              <CardHeader className="pb-4 border-b border-linear-hairline">
                <CardTitle className="text-xs font-semibold text-linear-ink uppercase tracking-wider">
                  Risk Score
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <span className="text-sm text-linear-ink">Change Scope</span>
                    <span className="text-sm font-mono text-linear-ink">{graph.node_count}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-sm text-linear-ink">Dependency Exposure</span>
                    <span className="text-sm font-mono text-linear-ink">{graph.edge_count}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-sm text-linear-ink">Behavioral Uncertainty</span>
                    <span className="text-sm font-mono text-linear-ink">5</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-sm text-linear-ink">Test Coverage Gap</span>
                    <span className="text-sm font-mono text-linear-ink">10</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-sm text-linear-ink">Security & Data Sensitivity</span>
                    <span className="text-sm font-mono text-linear-ink">5</span>
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>

          <Card className="p-0">
            <CardHeader className="px-6 pb-4 border-b border-linear-hairline">
              <div className="flex items-center gap-2">
                <Share2 className="w-5 h-5 text-linear-primary" />
                <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                  Affected Components
                </CardTitle>
              </div>
            </CardHeader>
            <CardContent className="p-0">
              <div className="divide-y border-b border-linear-hairline">
                {affectedComponents.map((c, i) => (
                  <div key={i} className="p-4 flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 rounded-md bg-linear-surface2 flex items-center justify-center">
                        <span className="text-[10px] font-mono text-linear-inkSubtle">
                          {c.type[0]}
                        </span>
                      </div>
                      <span className="text-sm text-linear-ink">{c.name}</span>
                    </div>
                    <Badge variant="default">{c.certainty}</Badge>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <Card className="p-5">
              <CardHeader className="pb-3 border-b border-linear-hairline">
                <CardTitle className="text-xs font-semibold text-linear-ink uppercase tracking-wider">
                  Certain Dependencies
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-2">
                  {certainDependencies.map((d, i) => (
                    <div key={i} className="flex items-center justify-between p-2 rounded-md bg-linear-surface1 border border-linear-hairline">
                      <span className="text-sm text-linear-ink">{d}</span>
                      <span className="text-[10px] text-linear-success font-mono">Certain</span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
            <Card className="p-5">
              <CardHeader className="pb-3 border-b border-linear-hairline">
                <CardTitle className="text-xs font-semibold text-linear-ink uppercase tracking-wider">
                  Inferred Dependencies
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-2">
                  {inferredDependencies.map((d, i) => (
                    <div key={i} className="flex items-center justify-between p-2 rounded-md bg-linear-surface1 border border-linear-hairline">
                      <span className="text-sm text-linear-inkSubtle">{d}</span>
                      <span className="text-[10px] text-linear-inkMuted font-mono">Inferred</span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>

          <Card className="p-6">
            <CardHeader className="pb-4 border-b border-linear-hairline">
              <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                Approval & Requirements
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-3 rounded-md bg-linear-surface1 border border-linear-hairline">
                  <p className="text-[10px] text-linear-inkSubtle uppercase tracking-wider font-medium mb-2">
                    Approval Required
                  </p>
                  <span className={`text-sm font-medium ${
                    approvalRequired ? 'text-linear-inkSubtle' : 'text-linear-success'
                  }`}>
                    {approvalRequired ? 'Yes' : 'No - automatic delivery eligible'}
                  </span>
                </div>
                <div className="p-3 rounded-md bg-linear-surface1 border border-linear-hairline">
                  <p className="text-[10px] text-linear-inkSubtle uppercase tracking-wider font-medium mb-2">
                    Required Tests
                  </p>
                  <ul className="space-y-1 text-[10px] text-linear-inkMuted">
                    {['test_api_routes', 'test_user_endpoints'].map((t, i) => (
                      <li key={i} className="flex items-center gap-1">
                        <span className="w-1 h-1 rounded-full bg-linear-success"></span>
                        {t}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
