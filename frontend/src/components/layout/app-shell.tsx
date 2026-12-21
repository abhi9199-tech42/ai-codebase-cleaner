'use client';

import { SidebarProvider } from './sidebar-context';
import Header from './header';
import Sidebar from './sidebar';

interface AppShellProps {
  children: React.ReactNode;
}

export default function AppShell({ children }: AppShellProps) {
  return (
    <SidebarProvider>
      <div className="relative flex h-screen flex-col overflow-hidden">
        <Header />
        <div className="flex flex-1 min-h-0">
          <Sidebar />
          <main className="flex-1 min-w-0 overflow-y-auto bg-[#010102] p-6 md:p-8 lg:ml-64">
            {children}
          </main>
        </div>
      </div>
    </SidebarProvider>
  );
}
