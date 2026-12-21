'use client';

import { usePathname, useRouter } from 'next/navigation';
import { Menu, X, ExternalLink } from 'lucide-react';
import { useState } from 'react';
import { useSidebar } from './sidebar-context';
import { API_BASE } from '@/lib/api';

interface HeaderProps {}

export default function Header({}: HeaderProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { toggle } = useSidebar();
  const [settingsOpen, setSettingsOpen] = useState(false);

  const backendRoot = API_BASE.replace(/\/api\/v1\/?$/, '');

  const titles: Record<string, string> = {
    '/': 'Project Overview',
    '/graph': 'Architecture Graph',
    '/health': 'Code Health',
    '/opportunities': 'Optimization Opportunities',
    '/dead-wait': 'Dead Wait Detector',
    '/impact': 'Dependency Impact',
    '/sandbox': 'Sandbox',
    '/history': 'Change History',
  };

  const handleImportProject = () => {
    if (pathname === '/') {
      const el = document.getElementById('import-card');
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        document.getElementById('import-path')?.focus();
      }
      return;
    }
    // Navigate to dashboard; the dashboard scrolls to #import-card on mount.
    router.push('/#import-card');
  };

  return (
    <>
      <header className="sticky top-0 z-20 shrink-0 h-16 border-b border-[#23252a] bg-[#010102]/95 backdrop-blur flex items-center justify-between px-6 lg:pl-64">
        <div className="flex items-center gap-4 min-w-0">
          <button
            onClick={toggle}
            className="md:hidden p-2 text-[#8a8f98] hover:text-[#f7f8f8] transition-colors"
            aria-label="Toggle menu"
          >
            <Menu className="w-5 h-5" />
          </button>
          <span className="font-display text-sm font-semibold text-[#f7f8f8] whitespace-nowrap truncate">
            {titles[pathname] || 'Dashboard'}
          </span>
        </div>
        <div className="flex items-center gap-3 shrink-0">
          <button
            onClick={handleImportProject}
            aria-label="Import Project"
            className="flex items-center gap-2 px-3 py-1.5 rounded-md border border-[#23252a] bg-[#0f1011] text-[#f7f8f8] text-xs font-medium hover:bg-[#141516] transition-colors whitespace-nowrap w-max shrink-0"
          >
            <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M22 2H2"></path><path d="M21 7v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path><polyline points="16 7 12 12 8 7"></polyline><line x1="12" y1="7" x2="12" y2="17"></line></svg>
            Import Project
          </button>
          <button
            onClick={() => setSettingsOpen(true)}
            className="px-3 py-1.5 rounded-md border border-[#23252a] bg-[#0f1011] text-[#f7f8f8] text-xs font-medium hover:bg-[#141516] transition-colors whitespace-nowrap"
          >
            Settings
          </button>
        </div>
      </header>

      {settingsOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm"
          onClick={() => setSettingsOpen(false)}
          role="dialog"
          aria-modal="true"
          aria-label="Settings"
        >
          <div
            className="w-full max-w-md rounded-lg border border-[#23252a] bg-[#0f1011] p-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-display text-base font-semibold text-[#f7f8f8]">Settings</h2>
              <button
                onClick={() => setSettingsOpen(false)}
                aria-label="Close settings"
                className="p-1 rounded hover:bg-[#141516] text-[#8a8f98] hover:text-[#f7f8f8]"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="space-y-3 text-xs">
              <div className="p-3 rounded-md bg-[#010102] border border-[#23252a]">
                <p className="text-[10px] uppercase tracking-wider text-[#8a8f98] mb-1">
                  Backend API
                </p>
                <p className="font-mono text-[#d0d6e0] break-all">{API_BASE}</p>
              </div>
              <div className="p-3 rounded-md bg-[#010102] border border-[#23252a]">
                <p className="text-[10px] uppercase tracking-wider text-[#8a8f98] mb-1">
                  Configuration
                </p>
                <p className="text-[#8a8f98] leading-relaxed">
                  Override the backend URL with the{' '}
                  <code className="font-mono text-[#d0d6e0]">NEXT_PUBLIC_API_URL</code>{' '}
                  environment variable (currently{' '}
                  <code className="font-mono text-[#d0d6e0]">{backendRoot}</code>) in{' '}
                  <code className="font-mono text-[#d0d6e0]">frontend/.env.local</code>.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <a
                  href={`${backendRoot}/docs`}
                  target="_blank"
                  rel="noreferrer"
                  className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded-md border border-[#23252a] bg-[#141516] text-[#f7f8f8] hover:bg-[#191a1b] transition-colors"
                >
                  API Docs <ExternalLink className="w-3 h-3" />
                </a>
                <a
                  href={`${backendRoot}/openapi.json`}
                  target="_blank"
                  rel="noreferrer"
                  className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded-md border border-[#23252a] bg-[#141516] text-[#f7f8f8] hover:bg-[#191a1b] transition-colors"
                >
                  OpenAPI <ExternalLink className="w-3 h-3" />
                </a>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
