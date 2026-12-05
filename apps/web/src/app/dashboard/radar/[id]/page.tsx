import { CompanyDetail } from "@/components/modules/radar/company-detail";

export const metadata = { title: "Company Intelligence — CIOS Radar" };

// Next 15: dynamic route params are a Promise in server components.
export default async function CompanyDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <CompanyDetail companyId={id} />;
}
