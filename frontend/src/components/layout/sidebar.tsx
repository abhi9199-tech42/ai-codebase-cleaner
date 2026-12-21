'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import {
  LayoutDashboard,
  GitGraph,
  Activity,
  Zap,
  Clock,
  Share2,
  Shield,
  History,
  X,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { useSidebar } from './sidebar-context';

interface NavItem {
  href: string;
  label: string;
  icon: React.ElementType;
}

const navItems: NavItem[] = [
  { href: '/', label: 'Dashboard', icon: LayoutDashboard },
  { href: '/graph', label: 'Architecture Graph', icon: GitGraph },
  { href: '/health', label: 'Code Health', icon: Activity },
  { href: '/opportunities', label: 'Optimization Opportunities', icon: Zap },
  { href: '/dead-wait', label: 'Dead Wait Detector', icon: Clock },
  { href: '/impact', label: 'Dependency Impact', icon: Share2 },
  { href: '/sandbox', label: 'Sandbox', icon: Shield },
  { href: '/history', label: 'Change History', icon: History },
];

export default function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { open, close } = useSidebar();

  const NavLinks = () => (
    <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
      {navItems.map((item) => {
        const Icon = item.icon;
        const isActive = pathname === item.href;
        return (
          <Link
            key={item.label}
            href={item.href}
            className={cn(
              'flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium transition-colors',
              isActive
                ? 'bg-[#141516] text-[#f7f8f8] border-r-2 border-[#5e6ad2]'
                : 'text-[#8a8f98] hover:text-[#f7f8f8] hover:bg-[#0f1011]',
            )}
            onClick={() => {
              router.push(item.href);
              close();
            }}
          >
            <Icon className="w-5 h-5 shrink-0" />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );

  const UserSection = () => (
    <div className="p-4 border-t border-[#23252a] bg-[#0f1011]">
      <div className="flex items-center gap-3">
        <div className="w-8 h-8 rounded-full bg-[#141516] border border-[#23252a] overflow-hidden">
          <span className="text-[10px] font-medium flex items-center justify-center w-full h-full text-[#8a8f98]">
            AB
          </span>
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-xs font-medium text-[#f7f8f8] truncate">Developer</p>
          <p className="text-[10px] text-[#8a8f98] truncate">
            ai-codebase-cleaner.local
          </p>
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar — always visible on desktop, hidden on mobile */}
      <aside className="fixed inset-y-0 left-0 z-20 w-64 bg-[#010102] border-r border-[#23252a] flex flex-col hidden lg:block">
        <div className="flex items-center justify-between h-16 px-4 border-b border-[#23252a] bg-[#010102] shrink-0">
          <Link href="/" className="flex items-center gap-2">
            <div className="w-7 h-7 bg-[#5e6ad2] rounded-md flex items-center justify-center">
              <span className="text-white text-[10px] font-bold tracking-tighter">AI</span>
            </div>
            <span className="font-display text-sm font-semibold tracking-tight text-[#f7f8f8]">
              Codebase Cleaner
            </span>
          </Link>
        </div>
        <NavLinks />
        {UserSection()}
      </aside>

      {/* Mobile sidebar — only rendered when open (no dark backdrop when closed) */}
      {open && (
        <>
          {/* Backdrop */}
          <div
            className="fixed inset-0 z-30 bg-black/60 backdrop-blur-sm"
            onClick={close}
          />
          {/* Sidebar panel */}
          <aside
            className="fixed inset-y-0 left-0 z-40 w-64 bg-[#010102] border-r border-[#23252a] flex flex-col transform transition-transform duration-300 translate-x-0"
          >
            <div className="flex items-center justify-between h-16 px-4 border-b border-[#23252a] bg-[#010102] shrink-0">
              <Link href="/" className="flex items-center gap-2">
                <div className="w-7 h-7 bg-[#5e6ad2] rounded-md flex items-center justify-center">
                  <span className="text-white text-[10px] font-bold tracking-tighter">AI</span>
                </div>
                <span className="font-display text-sm font-semibold tracking-tight text-[#f7f8f8]">
                  Codebase Cleaner
                </span>
              </Link>
              <button
                onClick={close}
                className="p-2 text-[#8a8f98] hover:text-[#f7f8f8] transition-colors"
                aria-label="Close menu"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <NavLinks />
            {UserSection()}
          </aside>
        </>
      )}
    </>
  );
}
