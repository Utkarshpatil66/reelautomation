import type { Metadata } from "next";
import { DashboardShell } from "@/components/dashboard-shell";
import { SubmissionProvider } from "@/components/submission-provider";
import "./globals.css";

export const metadata: Metadata = {
  title: "ReelAutomation | Reel workspace",
  description: "Manage your short-form video workflow in ReelAutomation.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full"><SubmissionProvider><DashboardShell>{children}</DashboardShell></SubmissionProvider></body>
    </html>
  );
}
