import { RiskDetail } from "@/components/modules/risk-register/risk-detail";

export const metadata = { title: "Risk Detail — CIOS Risk Register" };

export default function RiskDetailPage({ params }: { params: { id: string } }) {
  return <RiskDetail riskId={params.id} />;
}
