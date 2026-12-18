import React from "react";
import { getInitials } from "../utils/formatters.js";
import {
  ChatIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  CloseIcon,
  CompareIcon,
  DashboardIcon,
  LogOutIcon,
  SparklesIcon,
  UploadCloudIcon,
  UsersIcon
} from "./Icons.jsx";

export default function Sidebar({
  activeTab,
  onSelectTab,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  user,
  onLogout,
  compareCount,
  candidateCount,
  healthStatus
}) {
  const navItems = [
    { id: "dashboard", label: "Dashboard", icon: DashboardIcon },
    { id: "candidates", label: "Candidates", icon: UsersIcon, badge: candidateCount || null },
    { id: "upload", label: "Resume Upload", icon: UploadCloudIcon },
    { id: "compare", label: "Compare", icon: CompareIcon, badge: compareCount || null },
    { id: "chat", label: "AI Assistant", icon: ChatIcon }
  ];

  const handleNav = (id) => {
    onSelectTab(id);
    onCloseMobile();
  };

  return (
    <>
      {/* Mobile backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        aria-label="Primary Sidebar Navigation"
        className={`fixed inset-y-0 left-0 z-50 flex flex-col border-r border-slate-800/80 bg-[#080d1c]/95 backdrop-blur-xl transition-all duration-200 lg:sticky lg:top-0 lg:h-screen lg:shrink-0 lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        } ${collapsed ? "lg:w-20" : "w-64"}`}
      >
        {/* Brand header */}
        <div className="flex h-16 items-center justify-between border-b border-slate-800/80 px-4">
          <div className={`flex items-center gap-2.5 overflow-hidden ${collapsed ? "lg:justify-center lg:w-full" : ""}`}>
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-violet-600 text-white shadow-md shadow-indigo-950/60">
              <SparklesIcon className="h-5 w-5" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <div className="truncate text-sm font-bold tracking-tight text-white">
                  ResumeRanker <span className="text-violet-400">AI</span>
                </div>
                <div className="truncate text-[11px] text-slate-400">Talent Intelligence</div>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
            aria-label="Close navigation menu"
          >
            <CloseIcon className="h-5 w-5" />
          </button>

          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white lg:inline-flex"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <ChevronRightIcon className="h-4 w-4" />
            ) : (
              <ChevronLeftIcon className="h-4 w-4" />
            )}
          </button>
        </div>

        {/* Navigation links */}
        <nav className="flex-1 space-y-1.5 px-3 py-4">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleNav(item.id)}
                title={collapsed ? item.label : undefined}
                className={`group flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                  active
                    ? "bg-gradient-to-r from-blue-600/20 to-violet-600/20 text-white ring-1 ring-indigo-500/40"
                    : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-100"
                }`}
              >
                <span className={`flex items-center gap-3 ${collapsed ? "lg:mx-auto" : ""}`}>
                  <Icon
                    className={`h-5 w-5 shrink-0 ${
                      active ? "text-blue-400" : "text-slate-400 group-hover:text-slate-200"
                    }`}
                  />
                  <span className={collapsed ? "lg:hidden" : ""}>{item.label}</span>
                </span>
                {!collapsed && item.badge ? (
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
                      active
                        ? "bg-indigo-500/30 text-indigo-200"
                        : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {item.badge}
                  </span>
                ) : null}
              </button>
            );
          })}
        </nav>

        {/* Bottom user profile & logout */}
        <div className="border-t border-slate-800/80 p-3">
          {!collapsed && (
            <div className="mb-3 flex items-center justify-between rounded-xl border border-slate-800/80 bg-slate-900/60 px-3 py-2 text-xs">
              <span className="text-slate-400">Backend API</span>
              <span
                className={`inline-flex items-center gap-1.5 font-medium ${
                  healthStatus === "connected"
                    ? "text-emerald-400"
                    : healthStatus === "checking"
                    ? "text-slate-300"
                    : "text-rose-400"
                }`}
              >
                <span
                  className={`h-2 w-2 rounded-full ${
                    healthStatus === "connected"
                      ? "bg-emerald-400"
                      : healthStatus === "checking"
                      ? "bg-slate-400 animate-pulse"
                      : "bg-rose-400"
                  }`}
                />
                {healthStatus === "connected"
                  ? "Connected"
                  : healthStatus === "checking"
                  ? "Checking"
                  : "Offline"}
              </span>
            </div>
          )}

          <div className={`flex items-center gap-3 rounded-xl bg-slate-900/70 p-2.5 ${collapsed ? "lg:flex-col lg:gap-2" : ""}`}>
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-violet-600 text-xs font-bold text-white">
              {getInitials(user?.fullName)}
            </div>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <div className="truncate text-xs font-semibold text-white">
                  {user?.fullName || "Recruiter"}
                </div>
                <div className="truncate text-[11px] text-slate-400">{user?.email || ""}</div>
              </div>
            )}
            <button
              type="button"
              onClick={onLogout}
              title="Sign Out"
              aria-label="Sign Out"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-rose-500/15 hover:text-rose-300"
            >
              <LogOutIcon className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>
    </>
  );
}
