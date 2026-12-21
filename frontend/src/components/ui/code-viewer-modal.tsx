'use client';

import { useState } from 'react';
import { FileCode2, X } from 'lucide-react';
import { api } from '@/lib/api';

interface CodeViewerModalProps {
  projectId: string;
  openFile: { path: string; full_path?: string; content: string } | null;
  loading?: boolean;
  error?: string | null;
  onClose: () => void;
}

export function CodeViewerModal({
  projectId,
  openFile,
  loading = false,
  error = null,
  onClose,
}: CodeViewerModalProps) {
  const [editors, setEditors] = useState<Array<{ id: string; name: string }> | null>(null);
  const [showEditorPicker, setShowEditorPicker] = useState(false);
  const [editorStatus, setEditorStatus] = useState<string | null>(null);

  if (!openFile && !loading && !error) return null;

  const handleAskEditor = async () => {
    setEditorStatus(null);
    setShowEditorPicker((v) => !v);
    if (!editors) {
      try {
        const res = await api.getEditors();
        setEditors(res.editors || []);
      } catch (err) {
        setEditorStatus(`Failed to detect editors: ${(err as Error).message}`);
      }
    }
  };

  const handleLaunchEditor = async (editorId: string) => {
    if (!openFile) return;
    try {
      const res = (await api.openInEditor(projectId, openFile.path, editorId)) as {
        editor?: string;
      };
      setEditorStatus(`Opened in ${res.editor || editorId}`);
      setShowEditorPicker(false);
    } catch (err) {
      setEditorStatus(`Failed: ${(err as Error).message}`);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
      <div className="bg-linear-surface1 border border-linear-hairline rounded-lg w-full max-w-4xl max-h-[85vh] flex flex-col overflow-hidden shadow-2xl">
        <div className="flex items-center justify-between px-4 py-3 border-b border-linear-hairline">
          <div className="flex items-center gap-2 min-w-0">
            <FileCode2 className="w-4 h-4 text-[#34d399] shrink-0" />
            <span className="text-xs font-mono text-linear-ink truncate">
              {openFile?.path || 'Loading file...'}
            </span>
          </div>
          <div className="flex items-center gap-2 shrink-0 relative">
            {openFile && (
              <>
                <button
                  onClick={handleAskEditor}
                  className="px-2.5 py-1 rounded bg-linear-primary text-white text-xs font-medium hover:opacity-90 transition-opacity"
                >
                  Open in Editor
                </button>
                {showEditorPicker && (
                  <div className="absolute right-8 top-8 z-50 w-48 rounded-md border border-linear-hairline bg-linear-surface1 shadow-xl p-1.5">
                    <p className="text-[10px] uppercase tracking-wider text-linear-inkSubtle px-2 py-1">
                      Select Code Editor
                    </p>
                    {editors === null ? (
                      <p className="text-xs text-linear-inkSubtle px-2 py-1.5">Detecting…</p>
                    ) : editors.length === 0 ? (
                      <p className="text-xs text-red-400 px-2 py-1.5">No supported editors found</p>
                    ) : (
                      editors.map((ed) => (
                        <button
                          key={ed.id}
                          onClick={() => handleLaunchEditor(ed.id)}
                          className="w-full text-left px-2 py-1.5 text-xs text-linear-ink hover:bg-linear-surface2 rounded transition-colors"
                        >
                          {ed.name}
                        </button>
                      ))
                    )}
                  </div>
                )}
              </>
            )}
            <button
              onClick={() => {
                setShowEditorPicker(false);
                setEditorStatus(null);
                onClose();
              }}
              className="p-1 rounded hover:bg-linear-surface2 text-linear-inkSubtle hover:text-linear-ink"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
        <div className="flex-1 overflow-auto p-4 bg-[#0d1117]">
          {editorStatus && <p className="text-xs text-linear-primary mb-2">{editorStatus}</p>}
          {loading && <p className="text-xs text-linear-inkSubtle">Loading source code...</p>}
          {error && <p className="text-xs text-red-400">{error}</p>}
          {openFile && (
            <pre className="text-xs font-mono text-linear-ink leading-relaxed whitespace-pre">
              {openFile.content}
            </pre>
          )}
        </div>
      </div>
    </div>
  );
}
