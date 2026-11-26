import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "OOD-Verify Arena | Yapay Zeka Kural Değişimi ve Doğrulama Test Platformu",
  description:
    "Büyük Dil Modellerinin kural değişimlerinde (OOD) çözme ve doğrulama performansını ölçen sade test platformu.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="tr" suppressHydrationWarning>
      <body
        className="min-h-screen bg-slate-50 text-slate-900 antialiased selection:bg-indigo-100 selection:text-indigo-900"
        suppressHydrationWarning
      >
        {children}
      </body>
    </html>
  );
}
