import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/AppShell";

export const metadata: Metadata = {
  title: "JobScope – Job Market Insights Analyzer",
  description:
    "Interactive analytics dashboard exploring 123,849 historical LinkedIn job postings across technical skills, validated USD compensation, companies, and geography.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
