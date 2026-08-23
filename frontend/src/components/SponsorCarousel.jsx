import React, { useEffect, useState, useRef } from 'react';
import axios from 'axios';
import { API } from '../contexts/AuthContext';

const BACKEND = API.replace('/api', '');

export default function SponsorCarousel({ eventId = '', fallbackHeading = 'Our Corporate Members' }) {
  const [sponsors, setSponsors] = useState([]);
  const scrollRef = useRef(null);

  useEffect(() => {
    const params = eventId ? `?event_id=${eventId}` : '';
    axios.get(`${API}/public/sponsors${params}`).then(r => setSponsors(r.data || [])).catch(() => {});
  }, [eventId]);

  // Group sponsors by tier
  const tiers = {};
  sponsors.forEach(s => {
    const tier = s.tier || 'corporate';
    if (!tiers[tier]) tiers[tier] = { heading: s.heading || '', logos: [] };
    tiers[tier].logos.push(s);
    if (s.heading) tiers[tier].heading = s.heading;
  });

  const tierOrder = ['platinum', 'gold', 'silver', 'corporate'];
  const defaultHeadings = {
    corporate: fallbackHeading,
    platinum: 'Platinum Sponsors',
    gold: 'Gold Sponsors',
    silver: 'Silver Sponsors',
  };

  const sortedTiers = tierOrder.filter(t => tiers[t] && tiers[t].logos.length > 0);
  if (sortedTiers.length === 0) return null;

  return (
    <div data-testid="sponsor-carousel">
      {sortedTiers.map(tier => {
        const { heading, logos } = tiers[tier];
        const displayHeading = heading || defaultHeadings[tier] || tier;
        // Duplicate logos for infinite scroll effect
        const scrollLogos = [...logos, ...logos, ...logos];

        return (
          <div key={tier} style={{ padding: '40px 0', overflow: 'hidden' }}>
            <h3 style={{
              textAlign: 'center', fontFamily: 'Poppins, sans-serif', fontSize: '20px',
              fontWeight: 700, color: '#0c3c60', marginBottom: '28px',
              display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '16px'
            }}>
              <span style={{ width: '40px', height: '2px', background: '#1e7a4d' }} />
              {displayHeading}
              <span style={{ width: '40px', height: '2px', background: '#1e7a4d' }} />
            </h3>
            <div style={{ position: 'relative', overflow: 'hidden', maskImage: 'linear-gradient(to right, transparent, black 10%, black 90%, transparent)', WebkitMaskImage: 'linear-gradient(to right, transparent, black 10%, black 90%, transparent)' }}>
              <div
                ref={scrollRef}
                style={{
                  display: 'flex', gap: '48px', alignItems: 'center',
                  animation: `scrollLogos ${Math.max(15, logos.length * 5)}s linear infinite`,
                  width: 'max-content',
                }}
              >
                {scrollLogos.map((s, i) => {
                  const logoSrc = s.logo_url?.startsWith('/api') ? `${BACKEND}${s.logo_url}` : s.logo_url;
                  return (
                    <a key={`${s.id}-${i}`} href={s.website_url || '#'} target={s.website_url ? '_blank' : '_self'} rel="noreferrer"
                      style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0, opacity: 0.7, transition: 'opacity 0.3s', textDecoration: 'none' }}
                      onMouseEnter={e => e.currentTarget.style.opacity = '1'}
                      onMouseLeave={e => e.currentTarget.style.opacity = '0.7'}
                      title={s.name}
                    >
                      <img src={logoSrc} alt={s.name} style={{ height: tier === 'platinum' ? '70px' : tier === 'gold' ? '60px' : '50px', maxWidth: '180px', objectFit: 'contain', filter: 'grayscale(30%)', transition: 'filter 0.3s' }}
                        onMouseEnter={e => e.currentTarget.style.filter = 'grayscale(0%)'}
                        onMouseLeave={e => e.currentTarget.style.filter = 'grayscale(30%)'}
                      />
                    </a>
                  );
                })}
              </div>
            </div>
          </div>
        );
      })}
      <style>{`
        @keyframes scrollLogos {
          0% { transform: translateX(0); }
          100% { transform: translateX(-33.333%); }
        }
      `}</style>
    </div>
  );
}
