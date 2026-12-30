import { useEffect, useState } from "react";
import { BarChart2, DollarSign, ClipboardCheck, ScanSearch, GraduationCap, Bell, Settings, ChevronDown } from "lucide-react";
import { StatsTab } from "./components/stats-tab";
import { BillingTab } from "./components/billing-tab";
import { ApprovalTab } from "./components/approval-tab";
import { OcrReviewTab } from "./components/ocr-review-tab";
import { approvalApi } from "../lib/api";

const EDU_BLUE = "#0056b3";

const TABS = [
  { key: "stats", label: "Tổng quan & Thống kê", icon: BarChart2 },
  { key: "billing", label: "Quota & Chi phí", icon: DollarSign },
  { key: "approval", label: "Phê duyệt Tài liệu", icon: ClipboardCheck },
  { key: "ocr", label: "Duyệt OCR", icon: ScanSearch },
] as const;

type TabKey = (typeof TABS)[number]["key"];

// Tab hiện hành phản ánh vào URL (?tab=<key>) để reload/back-link giữ đúng tab —
// vì điều hướng trong admin là full page load (window.location.href), state React mất sạch.
function tabFromUrl(): TabKey {
  const t = new URLSearchParams(window.location.search).get("tab");
  return TABS.some((tab) => tab.key === t) ? (t as TabKey) : "stats";
}

export default function AdminApp() {
  const [activeTab, setActiveTab] = useState<TabKey>(tabFromUrl);
  // Số chờ duyệt THẬT cho badge cạnh tab "Phê duyệt Tài liệu" — trước đây là số 7 hardcode, không
  // tính từ dữ liệu gì cả. Fetch độc lập với ApprovalTab (chấp nhận gọi 2 lần): admin app này vốn
  // điều hướng kiểu full-page-load, không chia sẻ state sâu giữa các tab.
  const [pendingApprovalCount, setPendingApprovalCount] = useState<number | null>(null);

  useEffect(() => {
    approvalApi.documents("pending").then((res) => setPendingApprovalCount(res.counts.pending)).catch(() => {});
  }, []);

  // Đổi tab: cập nhật cả state lẫn URL. Tab mặc định "stats" → URL gọn "/admin" (bỏ ?tab);
  // replaceState (không push) để nút Back trình duyệt không phải bấm qua từng tab đã xem.
  const selectTab = (key: TabKey) => {
    setActiveTab(key);
    const url = key === "stats" ? "/admin" : `/admin?tab=${key}`;
    window.history.replaceState({}, "", url);
  };

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col" style={{ fontFamily: "'Inter', 'Segoe UI', system-ui, sans-serif" }}>
      {/* Top Header */}
      <header className="bg-white border-b border-gray-200 px-6 py-0 flex-shrink-0">
        <div className="flex items-center justify-between" style={{ height: 56 }}>
          {/* Logo & Brand */}
          <div className="flex items-center gap-3">
            <div
              className="flex items-center justify-center w-8 h-8"
              style={{ backgroundColor: EDU_BLUE }}
            >
              <GraduationCap size={18} className="text-white" />
            </div>
            <div className="flex flex-col leading-none">
              <span className="text-sm font-bold tracking-tight" style={{ color: EDU_BLUE }}>
                Somethink
              </span>
              <span className="text-xs text-gray-400 tracking-wide">Admin Dashboard</span>
            </div>
            <div className="h-6 w-px bg-gray-200 mx-2" />
            <span className="text-xs text-gray-400 uppercase tracking-widest">
              Hệ thống Quản trị
            </span>
          </div>

          {/* Right actions */}
          <div className="flex items-center gap-4">
            <button className="relative p-1.5 text-gray-400 hover:text-gray-600 transition-colors">
              <Bell size={17} />
              <span
                className="absolute top-0 right-0 w-2 h-2 rounded-full"
                style={{ backgroundColor: "#e74c3c" }}
              />
            </button>
            <button className="p-1.5 text-gray-400 hover:text-gray-600 transition-colors">
              <Settings size={17} />
            </button>
            <div className="h-6 w-px bg-gray-200" />
            <button className="flex items-center gap-2 text-sm text-gray-600 hover:text-gray-800 transition-colors">
              <div
                className="w-7 h-7 flex items-center justify-center text-xs font-bold text-white flex-shrink-0"
                style={{ backgroundColor: EDU_BLUE, borderRadius: 2 }}
              >
                AD
              </div>
              <span className="font-medium">Admin</span>
              <ChevronDown size={12} className="text-gray-400" />
            </button>
          </div>
        </div>
      </header>

      {/* Tab Navigation */}
      <nav className="bg-white border-b border-gray-200 px-6 flex-shrink-0">
        <div className="flex gap-0">
          {TABS.map((tab) => {
            const isActive = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                onClick={() => selectTab(tab.key)}
                className="relative flex items-center gap-2 px-5 py-3.5 text-sm font-medium transition-all border-b-2"
                style={{
                  borderBottomColor: isActive ? EDU_BLUE : "transparent",
                  color: isActive ? EDU_BLUE : "#6b7280",
                }}
              >
                <tab.icon size={15} />
                {tab.label}
                {tab.key === "approval" && pendingApprovalCount != null && pendingApprovalCount > 0 && (
                  <span
                    className="inline-flex items-center justify-center text-xs font-bold px-1.5 min-w-[18px] h-[18px] text-white"
                    style={{ backgroundColor: "#e74c3c", borderRadius: 9 }}
                  >
                    {pendingApprovalCount}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </nav>

      {/* Page content */}
      <main className="flex-1 px-6 py-6 max-w-screen-xl mx-auto w-full">
        {/* Breadcrumb */}
        <div className="flex items-center gap-1.5 text-xs text-gray-400 mb-5">
          <span>Somethink Admin</span>
          <span>/</span>
          <span className="font-medium" style={{ color: EDU_BLUE }}>
            {TABS.find((t) => t.key === activeTab)?.label}
          </span>
        </div>

        {activeTab === "stats" && <StatsTab />}
        {activeTab === "billing" && <BillingTab />}
        {activeTab === "approval" && <ApprovalTab />}
        {activeTab === "ocr" && <OcrReviewTab />}
      </main>

      {/* Footer */}
      <footer className="border-t border-gray-200 bg-white px-6 py-3 flex-shrink-0">
        <div className="flex items-center justify-between text-xs text-gray-400">
          <span>EduDocs Admin Dashboard © 2025</span>
          <span>Phiên bản 1.0.0 · Dữ liệu cập nhật: 17/12/2025 09:00</span>
        </div>
      </footer>
    </div>
  );
}
