import { ScanToBook } from '../../../components/marketplace/scan-to-book';

export default async function ScanPage({ params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  return <ScanToBook assetCode={decodeURIComponent(code)} />;
}
