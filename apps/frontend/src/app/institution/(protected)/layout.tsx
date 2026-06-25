import { InstitutionGuard } from "../institution-guard";

export default function InstitutionProtectedLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <InstitutionGuard>{children}</InstitutionGuard>;
}
