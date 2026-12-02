import { notFound } from 'next/navigation';
import { TaxInvoice } from '../../../../components/billing/tax-invoice';

export default async function CustomerInvoicePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const invoiceId = Number(id);
  if (!Number.isInteger(invoiceId) || invoiceId < 1) notFound();
  return <TaxInvoice invoiceId={invoiceId} />;
}
