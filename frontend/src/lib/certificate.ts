import { jsPDF } from 'jspdf';
import type { IssuedCertificate } from '../types';
import { formatLongDate } from './utils';

const EMERALD: [number, number, number] = [20, 99, 78];
const INK: [number, number, number] = [19, 36, 29];
const GOLD: [number, number, number] = [196, 146, 54];
const CREAM: [number, number, number] = [251, 247, 239];

function wrap(doc: jsPDF, text: string, x: number, y: number, maxWidth: number, lineHeight: number): number {
  const lines = doc.splitTextToSize(text, maxWidth) as string[];
  lines.forEach((line, i) => doc.text(line, x, y + i * lineHeight, { align: 'center' }));
  return y + lines.length * lineHeight;
}

export function downloadCertificatePdf(cert: IssuedCertificate): void {
  const doc = new jsPDF({ orientation: 'landscape', unit: 'pt', format: 'a4' });
  const W = doc.internal.pageSize.getWidth();
  const H = doc.internal.pageSize.getHeight();

  // Paper + border
  doc.setFillColor(...CREAM);
  doc.rect(0, 0, W, H, 'F');
  doc.setFillColor(...EMERALD);
  doc.rect(0, 0, 26, H, 'F');
  doc.setFillColor(...GOLD);
  doc.rect(26, 0, 5, H, 'F');
  doc.setDrawColor(20, 99, 78);
  doc.setLineWidth(0.8);
  doc.roundedRect(52, 34, W - 86, H - 68, 10, 10, 'S');
  doc.setDrawColor(196, 146, 54);
  doc.setLineWidth(0.5);
  doc.roundedRect(60, 42, W - 102, H - 84, 7, 7, 'S');

  // Brand
  doc.setFillColor(...EMERALD);
  doc.circle(100, 82, 15, 'F');
  doc.setTextColor(251, 247, 239);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(14);
  doc.text('H', 100, 87, { align: 'center' });
  doc.setTextColor(...INK);
  doc.setFontSize(17);
  doc.text('HelpX', 123, 88);
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9);
  doc.setTextColor(100, 112, 104);
  doc.text('NEIGHBOURS HELPING NEIGHBOURS', W - 78, 86, { align: 'right' });

  // Heading
  const centerX = W / 2 + 8;
  doc.setTextColor(...GOLD);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(9.5);
  doc.text('HELPX COMMUNITY SERVICE', centerX, 142, { align: 'center', charSpace: 2 });

  doc.setTextColor(...EMERALD);
  doc.setFont('times', 'bold');
  doc.setFontSize(37);
  const title = cert.title.replace('Certificate of ', '').replace('HelpX ', '');
  doc.text(cert.title.startsWith('Certificate of') ? 'Certificate of' : 'HelpX', centerX, 184, { align: 'center' });
  doc.setFontSize(40);
  doc.text(cert.title.startsWith('Certificate of') ? title : cert.title.replace('HelpX ', ''), centerX, 224, { align: 'center' });

  doc.setDrawColor(...GOLD);
  doc.setLineWidth(1.2);
  doc.line(centerX - 42, 238, centerX + 42, 238);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(10.5);
  doc.setTextColor(100, 112, 104);
  doc.text('This certificate is proudly presented to', centerX, 268, { align: 'center' });

  doc.setFont('times', 'bolditalic');
  doc.setFontSize(33);
  doc.setTextColor(...INK);
  doc.text(cert.recipientName || 'HelpX Volunteer', centerX, 306, { align: 'center' });

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(10.5);
  doc.setTextColor(70, 86, 78);
  const body = cert.subtitle || 'For verified community service with HelpX, and for turning spare hours into real, neighbourly help.';
  const endY = wrap(doc, body, centerX, 334, 430, 15);

  // Signatures
  const signY = H - 100;
  doc.setDrawColor(140, 148, 142);
  doc.setLineWidth(0.6);
  doc.line(centerX - 240, signY, centerX - 100, signY);
  doc.line(centerX + 100, signY, centerX + 240, signY);

  doc.setFont('times', 'italic');
  doc.setFontSize(15);
  doc.setTextColor(...INK);
  doc.text('HelpX Operations', centerX - 170, signY - 7, { align: 'center' });
  doc.text('Points & Rewards', centerX + 170, signY - 7, { align: 'center' });

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(8);
  doc.setTextColor(100, 112, 104);
  doc.text('HELPX OPERATIONS TEAM', centerX - 170, signY + 14, { align: 'center' });
  doc.text('HELPX POINTS & REWARDS', centerX + 170, signY + 14, { align: 'center' });

  // Footer with verification details
  doc.setFillColor(240, 246, 242);
  doc.roundedRect(centerX - 170, H - 69, 340, 25, 12, 12, 'F');
  doc.setFont('courier', 'normal');
  doc.setFontSize(8.2);
  doc.setTextColor(...EMERALD);
  doc.text(
    `CERT NO. ${cert.certificateNo}   ·   ISSUED ${formatLongDate(cert.issuedAt).toUpperCase()}   ·   STATUS ${cert.status.toUpperCase()}`,
    centerX,
    H - 53,
    { align: 'center' },
  );

  void endY;
  const safeName = cert.certificateNo.replace(/[^A-Z0-9-]/gi, '');
  doc.save(`HelpX-${safeName}.pdf`);
}
