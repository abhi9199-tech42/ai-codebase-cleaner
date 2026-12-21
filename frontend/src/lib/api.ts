const BASE_URL =
  (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000') + '/api/v1';

const API_KEY = process.env.NEXT_PUBLIC_API_KEY || '';

async function request(path: string, options: RequestInit = {}): Promise<any> {
  const url = `${BASE_URL}${path}`;
  let res: Response;
  try {
    res = await fetch(url, {
      cache: 'no-store',
      headers: {
        'Content-Type': 'application/json',
        ...(API_KEY ? { 'X-API-Key': API_KEY } : {}),
        ...options.headers,
      },
      ...options,
    });
  } catch (err) {
    throw new Error(
      `Cannot reach backend at ${BASE_URL}. Make sure the backend is running: uvicorn app.main:app --reload`,
    );
  }
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`API ${options.method || 'GET'} ${path}: ${res.status} ${text}`);
  }
  return res.json();
}

export const api = {
  health: () => request('/health', { cache: 'no-store' }).catch(() => null),

  getProjects: () => request('/projects/'),
  getProject: (id: string) => request(`/projects/${id}`),
  importProject: (body: {
    source_type: string;
    name?: string;
    local_path?: string;
    source_url?: string;
    zip_file_path?: string;
  }) => request('/projects/import', { method: 'POST', body: JSON.stringify(body) }),

  getGraph: (projectId: string) => request(`/graph/projects/${projectId}`),
  getFiles: (projectId: string) => request(`/projects/${projectId}/files`),
  getFileContent: (projectId: string, path?: string, fileId?: number) => {
    const params = new URLSearchParams();
    if (path) params.set('path', path);
    if (fileId !== undefined) params.set('file_id', String(fileId));
    return request(`/projects/${projectId}/file-content?${params.toString()}`) as Promise<{
      path: string;
      full_path?: string;
      content: string;
    }>;
  },
  getEditors: () =>
    request('/projects/editors') as Promise<{ editors: Array<{ id: string; name: string }> }>,
  openInEditor: (projectId: string, path: string, editorId: string) =>
    request('/projects/open-in-editor', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, path, editor_id: editorId }),
    }),
  reanalyze: (projectId: string) =>
    request(`/analysis/projects/${projectId}/reanalyze`, { method: 'POST' }),
  reanalyzeIncremental: (projectId: string) =>
    request(`/analysis/projects/${projectId}/reanalyze-incremental`, { method: 'POST' }),
  getSnapshot: (projectId: string) =>
    request(`/analysis/projects/${projectId}/snapshot`),
  runDetection: (projectId: string) =>
    request(`/detection/projects/${projectId}/run`, { method: 'POST' }),
  getFindings: (projectId: string) =>
    request(`/detection/projects/${projectId}/findings`),
  verifySnapshot: (projectId: string) =>
    request(`/analysis/projects/${projectId}/snapshot/verify`, { method: 'POST' }),

  computeScore: (projectId: string, componentType: string, componentId: number) =>
    request(
      `/scoring/projects/${projectId}/components/${componentType}/${componentId}`,
      { method: 'POST', body: JSON.stringify({}) },
    ),
  getScores: (projectId: string) => request(`/scoring/projects/${projectId}/scores`),

  createPatch: (body: {
    project_id: string;
    mode: string;
    description?: string;
    finding_id?: string | number;
    file_id?: number;
  }) => {
    const params = new URLSearchParams({
      project_id: body.project_id,
      mode: body.mode,
    });
    if (body.description) params.set('description', body.description);
    if (body.finding_id !== undefined && body.finding_id !== null) {
      params.set('finding_id', String(body.finding_id));
    }
    if (body.file_id !== undefined && body.file_id !== null) {
      params.set('file_id', String(body.file_id));
    }
    return request(`/patches/?${params.toString()}`, { method: 'POST' });
  },
  listPatches: (projectId?: string) =>
    request(`/patches/${projectId ? `?project_id=${projectId}` : ''}`),
  approvePatch: (patchId: string, body: { decision: string; decided_by: string }) =>
    request(`/approvals/${patchId}`, { method: 'POST', body: JSON.stringify(body) }),
  runValidation: (projectId: string, patchId: string) =>
    request(`/validation/run/${projectId}/${patchId}`, { method: 'POST' }),
  deliverBranch: (projectId: string) =>
    request(`/delivery/branch/${projectId}`, { method: 'POST' }),

  getSandboxStatus: () => request('/sandbox/status'),
  sandboxRun: (body: {
    command: string[];
    project_id?: string;
    require_isolated?: boolean;
    timeout_s?: number;
  }) => request('/sandbox/run', { method: 'POST', body: JSON.stringify(body) }),

  getHistory: () => request('/history/'),
};

// Backend URL helper (for displaying links to the API docs)
export const API_BASE = BASE_URL;
