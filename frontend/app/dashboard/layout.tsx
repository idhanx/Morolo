import { SignedIn } from "@/components/auth/SignedIn";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return <SignedIn>{children}</SignedIn>;
}
