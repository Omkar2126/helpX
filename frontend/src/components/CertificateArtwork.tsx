import { CheckCircle2 } from 'lucide-react';
import type { IssuedCertificate } from '../types';
import { formatLongDate } from '../lib/utils';
import { Logo } from './ui';

function titleParts(title: string) {
  if (title.startsWith('Certificate of ')) return { lead: 'Certificate of', main: title.replace('Certificate of ', '') };
  if (title.startsWith('HelpX ')) return { lead: 'HelpX', main: title.replace('HelpX ', '') };
  return { lead: '', main: title };
}

export function CertificateArtwork({ cert }: { cert: IssuedCertificate }) {
  const { lead, main } = titleParts(cert.title);
  const isAward = cert.title === 'HelpX Impact Award';
  const body = isAward
    ? 'For going beyond the ordinary: 25+ verified community tasks and a lasting contribution to neighbourhood life in New Delhi.'
    : cert.title === 'Certificate of Community Service'
      ? 'For 10+ verified community tasks and for turning spare hours into dependable, neighbourly support across New Delhi.'
      : 'For showing up for a neighbour with kindness and care, and for completing verified community tasks through HelpX.';
  return (
    <div className={`cert-art cert-art--${cert.title.includes('Impact') ? 'ink' : cert.title.includes('Community') ? 'gold' : 'emerald'}`}>
      <div className="cert-art__frame">
        <div className="cert-art__top">
          <Logo tone="dark" size="sm" />
          <span className="cert-art__kicker">HelpX Community Service</span>
        </div>
        <div className="cert-art__center">
          <span className="cert-art__lead">{lead}</span>
          <h3 className="cert-art__title">{main}</h3>
          <span className="cert-art__rule" />
          <span className="cert-art__presented">This certificate is proudly presented to</span>
          <span className="cert-art__name">{cert.recipientName}</span>
          <p className="cert-art__body">{body}</p>
        </div>
        <div className="cert-art__bottom">
          <div className="cert-art__sign">
            <span className="cert-art__signature">Aditi Rao</span>
            <span className="cert-art__sign-rule" />
            <span className="cert-art__sign-role">Operations Lead, HelpX</span>
          </div>
          <div className="cert-art__seal" aria-hidden>
            <CheckCircle2 size={22} />
            <span>Verified</span>
          </div>
          <div className="cert-art__sign">
            <span className="cert-art__signature">Dr. Nandini Bose</span>
            <span className="cert-art__sign-rule" />
            <span className="cert-art__sign-role">Community Reviewer</span>
          </div>
        </div>
        <div className="cert-art__meta">
          <span>No. {cert.certificateNo}</span>
          <span>Issued {formatLongDate(cert.issuedAt)}</span>
          <span>{cert.status === 'revoked' ? 'Revoked' : 'Verify at helpx.org/verify'}</span>
        </div>
      </div>
    </div>
  );
}
