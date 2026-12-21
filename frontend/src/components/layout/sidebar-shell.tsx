'use client';

import { SidebarProvider } from './sidebar-context';
import Sidebar from './sidebar';

interface SidebarShellProps {
  children: React.ReactNode;
}

export default function SidebarShell({ children }: SidebarShellProps) {
  return (
    <SidebarProvider>
      <div className="flex flex-1 overflow-hidden relative">
        <Sidebar />
        <main
          className={`flex-1 overflow-y-auto bg-[#010102] p-6 md:p-8 transition-all duration-300 md:ml-64`}
        >
          {children}
        </main>
      </div>
    </SidebarProvider>
  );
}
