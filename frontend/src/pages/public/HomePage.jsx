import React, { useEffect, useState, useRef, useCallback } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';
import Slider from 'react-slick';
import 'slick-carousel/slick/slick.css';
import 'slick-carousel/slick/slick-theme.css';
import PublicNavbar from '../../components/public/PublicNavbar';
import PublicFooter from '../../components/public/PublicFooter';
import SponsorCarousel from '../../components/SponsorCarousel';
import HomepagePopup from '../../components/HomepagePopup';
import { Calendar, Users, BookOpen, ArrowRight, Award, FlaskConical, ChevronLeft, ChevronRight } from 'lucide-react';
import SEOHead from '../../components/SEOHead';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

const FALLBACK_HERO = "https://images.unsplash.com/photo-1530836369250-ef72a3f5cda8?w=900&q=80";

function membershipStatCards(plans, categories) {
  const normalize = value => String(value ?? '').trim().toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const family = value => {
    const key = normalize(value).replace(/\b(?:membership|memberships|member|members|plan|plans)\b/g, ' ').replace(/\s+/g,' ').trim();
    const aliases = {
      academic:'academic', academics:'academic',
      entrepreneur:'entrepreneur', entrepreneurs:'entrepreneur',
      corporate:'corporate', corporates:'corporate',
      international:'international', 'international delegate':'international', 'international delegates':'international',
      student:'student', students:'student', 'ug student':'student', 'ug students':'student', 'undergraduate student':'student', 'undergraduate students':'student', 'under graduate students':'student', 'under graduate student':'student',
      farmer:'farmer', farmers:'farmer', 'small scale farmer':'farmer', 'small scale farmers':'farmer'
    };
    return Object.prototype.hasOwnProperty.call(aliases,key) ? aliases[key] : '';
  };
  const cards = Array.from(new Map(plans.filter(p => p && typeof p.key==='string' && p.key.trim() && p.enabled!==false).map(p=>[p.key,{key:p.key,label:p.label||p.name||p.key,count:0}])).values());
  let unmatched=0;
  for (const [raw,value] of Object.entries(categories||{})) {
    const count=Number(value);
    if (!Number.isSafeInteger(count)||count<=0) continue;
    const exact=cards.find(p=>p.key===raw);
    const normalized=cards.filter(p=>[p.key,p.label].some(v=>normalize(v)===normalize(raw)));
    const group=family(raw);
    const aliases=group?cards.filter(p=>[p.key,p.label].some(v=>family(v)===group)):[];
    const match=exact || (normalized.length===1?normalized[0]:null) || (normalized.length===0&&aliases.length===1?aliases[0]:null);
    if(match)match.count+=count;else unmatched+=count;
  }
  return {cards,unmatched};
}

function AnimatedCounter({ target, duration = 2000 }) {
  const [count, setCount] = useState(0);
  const ref = useRef(null);
  const started = useRef(false);

  const startAnimation = useCallback(() => {
    if (started.current || target <= 0) return;
    started.current = true;
    const steps = 60;
    const increment = target / steps;
    let current = 0;
    const timer = setInterval(() => {
      current += increment;
      if (current >= target) {
        setCount(target);
        clearInterval(timer);
      } else {
        setCount(Math.floor(current));
      }
    }, duration / steps);
  }, [target, duration]);

  useEffect(() => {
    const observer = new IntersectionObserver(
      ([entry]) => { if (entry.isIntersecting) startAnimation(); },
      { threshold: 0.3 }
    );
    if (ref.current) observer.observe(ref.current);
    return () => observer.disconnect();
  }, [startAnimation]);

  return <span ref={ref}>{count.toLocaleString()}</span>;
}

function SlickArrow({ className, onClick, direction }) {
  return (
    <button
      data-testid={`slider-arrow-${direction}`}
      onClick={onClick}
      style={{
        position: 'absolute', top: '50%', transform: 'translateY(-50%)',
        [direction === 'prev' ? 'left' : 'right']: '20px',
        zIndex: 10, background: 'rgba(255,255,255,0.15)', backdropFilter: 'blur(4px)',
        border: '1px solid rgba(255,255,255,0.3)', borderRadius: '50%',
        width: '44px', height: '44px', display: 'flex', alignItems: 'center', justifyContent: 'center',
        cursor: 'pointer', color: 'white', transition: 'background 0.2s ease'
      }}
      onMouseEnter={e => e.currentTarget.style.background = 'rgba(255,255,255,0.3)'}
      onMouseLeave={e => e.currentTarget.style.background = 'rgba(255,255,255,0.15)'}
    >
      {direction === 'prev' ? <ChevronLeft size={22} /> : <ChevronRight size={22} />}
    </button>
  );
}

export default function HomePage() {
  const [stats, setStats] = useState({ total_members: 0, total_events: 0, total_publications: 0, upcoming_events: 0 });
  const [events, setEvents] = useState([]);
  const [news, setNews] = useState([]);
  const [executive, setExecutive] = useState([]);
  const [sliders, setSliders] = useState(null);
  const [plans, setPlans] = useState([]);
  const [planLoadState,setPlanLoadState]=useState('loading');
  const [pc, setPc] = useState(null);
  const [memberStats, setMemberStats] = useState(null);
  const memberBreakdown = membershipStatCards(plans, memberStats?.categories);
  const unmatchedMembers = memberBreakdown.unmatched + Number(memberStats?.unmatched || 0);

  useEffect(() => {
    axios.get(`${API}/public/stats`).then(r => setStats(r.data)).catch(() => {});
    axios.get(`${API}/public/member-stats`).then(r => setMemberStats(r.data)).catch(() => {});
    axios.get(`${API}/public/events`).then(r => setEvents(r.data.slice(0, 3))).catch(() => {});
    axios.get(`${API}/public/news`).then(r => setNews(r.data.slice(0, 3))).catch(() => {});
    axios.get(`${API}/public/executive`).then(r => setExecutive(r.data.slice(0, 3))).catch(() => {});
    axios.get(`${API}/public/sliders`).then(r => setSliders(r.data)).catch(() => {});
    axios.get(`${API}/public/page-content/home`).then(r => setPc(r.data)).catch(() => {});
    axios.get(`${API}/public/membership-plans`).then(r => {setPlans(Array.isArray(r.data)?r.data:[]);setPlanLoadState('loaded');}).catch(() => setPlanLoadState('error'));
  }, []);

  const sliderSettings = {
    dots: true, infinite: (sliders || []).length > 1, speed: 600,
    slidesToShow: 1, slidesToScroll: 1, autoplay: true, autoplaySpeed: 5000,
    pauseOnHover: true, fade: true,
    prevArrow: <SlickArrow direction="prev" />,
    nextArrow: <SlickArrow direction="next" />,
    appendDots: dots => (
      <div style={{ position: 'absolute', bottom: '24px', width: '100%' }}>
        <ul style={{ margin: 0, padding: 0, display: 'flex', justifyContent: 'center', gap: '8px', listStyle: 'none' }}>{dots}</ul>
      </div>
    ),
    customPaging: () => (
      <div style={{ width: '10px', height: '10px', borderRadius: '50%', background: 'rgba(255,255,255,0.4)', border: '1px solid rgba(255,255,255,0.6)', transition: 'all 0.3s ease', cursor: 'pointer' }} />
    ),
  };

  const resolveImg = (url) => {
    if (!url) return FALLBACK_HERO;
    return url.startsWith('/') ? `${process.env.REACT_APP_BACKEND_URL}${url}` : url;
  };

  const PLAN_COLORS = ['#0c3c60', '#1e7a4d', '#7c3aed', '#d97706'];
  const PLAN_BGS = ['#dbeafe', '#d1fae5', '#ede9fe', '#fef3c7'];

  const renderHero = () => {
    // Loading state — show minimal placeholder (no flash of fallback)
    if (sliders === null) {
      return <section style={{ height: 'clamp(300px, 45vw, 520px)', background: '#0c3c60' }} />;
    }
    if (sliders.length === 0) {
      return (
        <section data-testid="hero-fallback" className="hero-slide-outer" style={{ position: 'relative', display: 'flex', alignItems: 'center', overflow: 'hidden' }}>
          <div style={{ position: 'absolute', inset: 0, background: '#0c3c60', zIndex: 0 }} />
          <div style={{ position: 'absolute', inset: 0, zIndex: 1, backgroundImage: `url(${FALLBACK_HERO})`, backgroundSize: 'cover', backgroundPosition: 'center', opacity: 0.2 }} />
          <div className="hero-slide-content">
            <div style={{ maxWidth: '680px' }}>
              <h1 className="hero-slide-title">
                Indian Dairy Scientists<br /><span style={{ color: '#4ade80' }}>& Entrepreneurs</span> Association
              </h1>
              <p className="hero-slide-subtitle">
                Bridging dairy science, innovation, and entrepreneurship for the sustainable growth of India's dairy sector.
              </p>
              <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
                <Link to="/apply" data-testid="hero-join-btn" className="btn-primary" style={{ textDecoration: 'none', padding: '14px 28px', fontSize: '15px' }}>Become a Member <ArrowRight size={16} /></Link>
              </div>
            </div>
          </div>
        </section>
      );
    }
    return (
      <section data-testid="hero-slider" style={{ position: 'relative' }}>
        <style>{`
          .hero-slider .slick-dots li div { background: rgba(255,255,255,0.4); }
          .hero-slider .slick-dots li.slick-active div { background: white !important; transform: scale(1.3); }
          .hero-slider .slick-slide > div { line-height: 0; }
          .hero-slide-img { width: 100%; aspect-ratio: 2 / 1; object-fit: cover; display: block; }
          @media (max-width: 768px) { .hero-slide-img { aspect-ratio: auto; height: 280px; } }
        `}</style>
        <Slider {...sliderSettings} className="hero-slider">
          {sliders.map((slide, idx) => (
            <div key={slide.id}>
              <div style={{ width: '100%', position: 'relative', overflow: 'hidden' }}>
                <img
                  src={resolveImg(slide.image_url)}
                  alt={`Slide ${idx + 1}`}
                  data-testid={`slider-image-${idx}`}
                  className="hero-slide-img"
                />
              </div>
            </div>
          ))}
        </Slider>
      </section>
    );
  };

  return (
    <div style={{ background: 'white' }}>
      <SEOHead page="home" fallback={{ title: 'IDSEA - Indian Dairy Scientists and Entrepreneurs Association', description: 'Join IDSEA - India\'s premier platform for dairy scientists, academicians, technologists and entrepreneurs.' }} />
      <HomepagePopup />
      <PublicNavbar />
      {renderHero()}

      {/* Stats Section */}
      <section style={{ background: '#f8fafc', padding: '60px 24px' }}>
        <div style={{ maxWidth: '1280px', margin: '0 auto' }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '20px' }}>
            {[
              { icon: Users, value: stats.total_members, label: 'Total Members', color: '#0c3c60', bg: '#dbeafe' },
              { icon: Calendar, value: stats.upcoming_events, label: 'Upcoming Events', color: '#1e7a4d', bg: '#d1fae5' },
              { icon: BookOpen, value: stats.total_publications, label: 'Publications', color: '#7c3aed', bg: '#ede9fe' },
              { icon: Award, value: stats.total_events, label: 'Events Conducted', color: '#d97706', bg: '#fef3c7' },
            ].map(({ icon: Icon, value, label, color, bg }) => (
              <div key={label} className="stat-card" data-testid={`stat-${label.toLowerCase().replace(/\s+/g, '-')}`}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '12px' }}>
                  <div style={{ width: '42px', height: '42px', borderRadius: '10px', background: bg, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    <Icon size={20} style={{ color }} />
                  </div>
                </div>
                <div style={{ fontSize: '2rem', fontWeight: 800, color, fontFamily: 'Poppins, sans-serif', lineHeight: 1 }}>{value}</div>
                <div style={{ fontSize: '13px', color: '#6b7280', marginTop: '4px', fontFamily: 'Inter, sans-serif' }}>{label}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* About Section */}
      <section style={{ padding: '80px 24px' }}>
        <div style={{ maxWidth: '1280px', margin: '0 auto', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '60px', alignItems: 'center' }}>
          <div>
            <div style={{ color: '#1e7a4d', fontWeight: 600, fontSize: '13px', textTransform: 'uppercase', letterSpacing: '1px', marginBottom: '12px', fontFamily: 'Poppins, sans-serif' }}>{pc?.about_title || 'About IDSEA'}</div>
            <h2 style={{ fontFamily: 'Poppins, sans-serif', fontSize: 'clamp(24px, 3vw, 36px)', fontWeight: 700, color: '#0c3c60', lineHeight: 1.3, marginBottom: '20px' }}>
              {pc?.about_subtitle || 'A Platform for Dairy Science & Entrepreneurship'}
            </h2>
            <div style={{ color: '#4b5563', fontSize: '15px', lineHeight: 1.8, marginBottom: '16px', fontFamily: 'Inter, sans-serif' }} dangerouslySetInnerHTML={{ __html: pc?.about_description || 'IDSEA is a national professional and scientific body that bridges the gap between dairy scientists and industry professionals.' }} />
            <div style={{ color: '#4b5563', fontSize: '15px', lineHeight: 1.8, marginBottom: '28px', fontFamily: 'Inter, sans-serif' }} dangerouslySetInnerHTML={{ __html: pc?.about_description2 || 'Headquartered at VCRI, Namakkal, Tamil Nadu, we operate with an all-India mandate to foster innovation, research, and sustainable growth.' }} />
            <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
              <Link to="/about" className="btn-primary" style={{ textDecoration: 'none' }}>Know More <ArrowRight size={14} /></Link>
              <Link to="/members" style={{ color: '#0c3c60', textDecoration: 'none', padding: '10px 20px', fontFamily: 'Poppins, sans-serif', fontWeight: 500, fontSize: '14px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                View Members <ArrowRight size={14} />
              </Link>
            </div>
          </div>
          <div style={{ position: 'relative' }}>
            <img src={pc?.about_image || 'https://images.unsplash.com/photo-1532094349884-543559059a6d?w=600&q=80'} alt="Dairy Science" style={{ width: '100%', borderRadius: '16px', boxShadow: '0 20px 40px rgba(0,0,0,0.12)', objectFit: 'cover', height: '400px' }} />
            <div style={{
              position: 'absolute', bottom: '-20px', left: '-20px',
              background: '#1e7a4d', color: 'white', padding: '20px 24px', borderRadius: '12px',
              boxShadow: '0 8px 24px rgba(30,122,77,0.3)'
            }}>
              <div style={{ fontSize: '2rem', fontWeight: 800, fontFamily: 'Poppins, sans-serif' }}>{plans.length || 3}</div>
              <div style={{ fontSize: '12px', fontFamily: 'Inter, sans-serif', opacity: 0.9 }}>Membership Types</div>
            </div>
          </div>
        </div>
      </section>

      {/* Membership Types */}
      <section style={{ background: '#f8fafc', padding: '80px 24px' }}>
        <div style={{ maxWidth: '1280px', margin: '0 auto' }}>
          <div style={{ textAlign: 'center', marginBottom: '48px' }}>
            <h2 className="section-title">{pc?.membership_title || 'Membership Types'}</h2>
            <p className="section-subtitle">{pc?.membership_subtitle || "Join IDSEA and be part of India's premier dairy science community"}</p>
          </div>
          <div className="idsea-membership-cards idsea-membership-cards--home">
            {plans.length===0 && <p className="idsea-membership-empty" style={{color:'#64748b',textAlign:'center'}}>{planLoadState==='loading'?'Loading membership plans…':planLoadState==='error'?'Membership plans are temporarily unavailable. Please try again.':'No membership plans are currently available.'}</p>}
            {plans.map((plan, idx) => {
              const color = PLAN_COLORS[idx % PLAN_COLORS.length];
              const bg = PLAN_BGS[idx % PLAN_BGS.length];
              const feeStr = plan.key === 'international' ? `$${plan.fee_usd}` : `\u20B9${(plan.fee_inr || 0).toLocaleString()}`;
              const features = plan.features || [];
              const vm = plan.validity_months || 0;
              const validityLabel = vm > 0 ? (vm >= 12 ? `${Math.round(vm / 12)} Year${vm >= 24 ? 's' : ''} Membership` : `${vm} Month${vm > 1 ? 's' : ''} Membership`) : 'Lifetime Membership';
              const isLifetime = vm === 0;
              return (
                <div key={plan.key || plan.label} className="idsea-membership-card" style={{
                  background: 'white', borderRadius: '16px', padding: '18px',
                  boxShadow: '0 4px 12px rgba(0,0,0,0.06)',
                  border: '1px solid #e5e7eb',
                  position: 'relative', transition: 'transform 0.2s ease, box-shadow 0.2s ease'
                }}
                  onMouseEnter={e => { e.currentTarget.style.transform = 'translateY(-4px)'; e.currentTarget.style.boxShadow = '0 16px 40px rgba(0,0,0,0.12)'; }}
                  onMouseLeave={e => { e.currentTarget.style.transform = 'translateY(0)'; e.currentTarget.style.boxShadow = '0 4px 12px rgba(0,0,0,0.06)'; }}
                >
                  <div style={{ width: '48px', height: '48px', borderRadius: '12px', background: bg, display: 'flex', alignItems: 'center', justifyContent: 'center', marginBottom: '16px' }}>
                    <FlaskConical size={22} style={{ color }} />
                  </div>
                  <h3 style={{ fontFamily: 'Poppins, sans-serif', fontSize: '17px', fontWeight: 700, color: '#111827', marginBottom: '8px' }}>{plan.label || plan.name}</h3>
                  <div style={{ fontSize: 'clamp(22px, 2vw, 30px)', fontWeight: 800, color, fontFamily: 'Poppins, sans-serif', marginBottom: '8px' }}>{feeStr}</div>
                  <p style={{ fontSize: '13px', color: '#6b7280', lineHeight: 1.6, marginBottom: '20px', fontFamily: 'Inter, sans-serif' }}>{plan.description}</p>
                  {features.length > 0 && (
                    <ul style={{ listStyle: 'none', padding: 0, margin: '0 0 16px', display: 'flex', flexDirection: 'column', gap: '8px' }}>
                      {features.map(f => (
                        <li key={f} style={{ display: 'flex', gap: '8px', fontSize: '13px', color: '#374151', fontFamily: 'Inter, sans-serif' }}>
                          <span style={{ color: '#1e7a4d', fontWeight: 700, flexShrink: 0 }}>&#10003;</span>{f}
                        </li>
                      ))}
                    </ul>
                  )}
                  {/* Validity Badge */}
                  <div className="idsea-membership-validity" style={{
                    textAlign: 'center', padding: '8px 6px', borderRadius: '8px', marginBottom: '14px',
                    background: isLifetime ? '#f0fdf4' : '#fffbeb',
                    border: isLifetime ? '1px solid #bbf7d0' : '1px solid #fde68a',
                  }}>
                    <span style={{ fontSize: '12px', fontWeight: 700, fontFamily: 'Poppins, sans-serif', color: isLifetime ? '#065f46' : '#92400e' }}>
                      {isLifetime ? '♾ ' : '⏱ '}{validityLabel}
                    </span>
                  </div>
                  <Link to="/apply" style={{
                    display: 'block', textAlign: 'center', textDecoration: 'none',
                    padding: '10px', borderRadius: '8px', fontWeight: 600,
                    fontFamily: 'Poppins, sans-serif', fontSize: '14px',
                    background: 'transparent',
                    color: color,
                    border: `2px solid ${color}`,
                    transition: 'all 0.2s ease'
                  }}>
                    Apply Now
                  </Link>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Events Section */}
      {events.length > 0 && (
        <section style={{ padding: '80px 24px' }}>
          <div style={{ maxWidth: '1280px', margin: '0 auto' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', marginBottom: '40px', flexWrap: 'wrap', gap: '16px' }}>
              <div>
                <h2 className="section-title">{pc?.events_title || 'Upcoming Events'}</h2>
                <p style={{ color: '#6b7280', margin: 0, fontFamily: 'Inter, sans-serif' }}>{pc?.events_subtitle || 'Conferences, workshops, and seminars'}</p>
              </div>
              <Link to="/events" style={{ color: '#1e7a4d', textDecoration: 'none', fontWeight: 600, fontSize: '14px', fontFamily: 'Poppins, sans-serif', display: 'flex', alignItems: 'center', gap: '4px' }}>
                View All <ArrowRight size={14} />
              </Link>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '24px' }}>
              {events.map(event => (
                <div key={event.id} className="event-card">
                  <div style={{ background: '#0c3c60', padding: '20px', minHeight: '120px', display: 'flex', flexDirection: 'column', justifyContent: 'flex-end', position: 'relative', overflow: 'hidden' }}>
                    {event.image_url && <img src={event.image_url} alt={event.title} style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', opacity: 0.3 }} />}
                    <div style={{ position: 'relative', zIndex: 1 }}>
                      <div style={{ background: '#1e7a4d', display: 'inline-block', padding: '3px 10px', borderRadius: '4px', fontSize: '11px', color: 'white', fontWeight: 600, fontFamily: 'Poppins, sans-serif', marginBottom: '8px' }}>
                        {event.status?.toUpperCase()}
                      </div>
                      <div style={{ color: 'rgba(255,255,255,0.8)', fontSize: '12px', fontFamily: 'Inter, sans-serif' }}>{event.date}</div>
                    </div>
                  </div>
                  <div style={{ padding: '20px' }}>
                    <h3 style={{ fontFamily: 'Poppins, sans-serif', fontSize: '15px', fontWeight: 700, color: '#111827', marginBottom: '8px', lineHeight: 1.4 }}>{event.title}</h3>
                    <div style={{ fontSize: '13px', color: '#6b7280', fontFamily: 'Inter, sans-serif', marginBottom: '4px' }}>{event.venue}</div>
                    {event.registration_fee > 0 && (
                      <div style={{ fontSize: '13px', color: '#1e7a4d', fontWeight: 600, fontFamily: 'Poppins, sans-serif', marginTop: '8px' }}>
                        Registration: &#8377;{event.registration_fee}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

      {/* News Section */}
      {news.length > 0 && (
        <section style={{ background: '#f8fafc', padding: '80px 24px' }}>
          <div style={{ maxWidth: '1280px', margin: '0 auto' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', marginBottom: '40px', flexWrap: 'wrap', gap: '16px' }}>
              <div>
                <h2 className="section-title">{pc?.news_title || 'Latest News'}</h2>
                <p style={{ color: '#6b7280', margin: 0, fontFamily: 'Inter, sans-serif' }}>{pc?.news_subtitle || 'Scientific updates and announcements'}</p>
              </div>
              <Link to="/events" style={{ color: '#1e7a4d', textDecoration: 'none', fontWeight: 600, fontSize: '14px', fontFamily: 'Poppins, sans-serif', display: 'flex', alignItems: 'center', gap: '4px' }}>
                View All <ArrowRight size={14} />
              </Link>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '24px' }}>
              {news.map(item => (
                <div key={item.id} className="news-card">
                  {item.image_url && <img src={item.image_url} alt={item.title} style={{ width: '100%', height: '160px', objectFit: 'cover' }} />}
                  <div style={{ padding: '20px' }}>
                    <span style={{ fontSize: '11px', fontWeight: 600, color: '#1e7a4d', textTransform: 'uppercase', letterSpacing: '0.5px', fontFamily: 'Poppins, sans-serif' }}>{item.category}</span>
                    <h3 style={{ fontFamily: 'Poppins, sans-serif', fontSize: '15px', fontWeight: 700, color: '#111827', margin: '8px 0', lineHeight: 1.4 }}>{item.title}</h3>
                    <div style={{ fontSize: '13px', color: '#6b7280', lineHeight: 1.6, fontFamily: 'Inter, sans-serif', margin: 0, display: '-webkit-box', WebkitLineClamp: 3, WebkitBoxOrient: 'vertical', overflow: 'hidden' }} dangerouslySetInnerHTML={{ __html: item.content }} />
                    <div style={{ fontSize: '12px', color: '#9ca3af', marginTop: '12px', fontFamily: 'Inter, sans-serif' }}>{item.published_date}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

      {/* Member Registration Infographic */}
      {memberStats && memberStats.total > 0 && (
        <section data-testid="member-stats-section" style={{ background: 'linear-gradient(135deg, #f0f9ff 0%, #e0f2fe 50%, #f0f9ff 100%)', padding: '80px 24px' }}>
          <div style={{ maxWidth: '1100px', margin: '0 auto', textAlign: 'center' }}>
            <h2 className="section-title" style={{ color: '#0c3c60' }}>Our Growing Community</h2>
            <p className="section-subtitle" style={{ marginBottom: '48px' }}>Members registered across all categories</p>

            {/* Total Members - Big Number */}
            <div data-testid="total-members-counter" style={{ marginBottom: '48px' }}>
              <div style={{ fontSize: 'clamp(48px, 6vw, 72px)', fontWeight: 800, fontFamily: 'Poppins, sans-serif', color: '#0c3c60', lineHeight: 1 }}>
                <AnimatedCounter target={memberStats.total} />+
              </div>
              <div style={{ fontSize: '16px', color: '#64748b', fontFamily: 'Inter, sans-serif', marginTop: '8px', fontWeight: 500 }}>
                Total Registered Members
              </div>
            </div>

            {/* Category Cards: only enabled catalogue plans, each legacy record bucket counted once. */}
            {planLoadState==='loading'&&<p role="status" style={{color:'#64748b'}}>Loading membership categories…</p>}
            {planLoadState==='error'&&<p role="status" style={{color:'#64748b'}}>Membership category breakdown temporarily unavailable.</p>}
            <div className="idsea-membership-cards idsea-membership-cards--stats" style={{ maxWidth: '1100px', margin: '0 auto' }}>
              {memberBreakdown.cards.map(({key,label,count},idx) => {
                const colors=['#2563eb','#059669','#7c3aed','#dc2626','#ec4899','#0f766e'];
                const cat={key,label,icon:Users,color:colors[idx%colors.length],bg:PLAN_BGS[idx%PLAN_BGS.length],border:'#e2e8f0'};
                const Icon = cat.icon;
                return (
                  <div key={cat.key} data-testid={`stat-${cat.key}`} className="idsea-membership-card" style={{
                    background: 'white', borderRadius: '16px', padding: '24px 12px',
                    boxShadow: '0 4px 16px rgba(0,0,0,0.06)', border: `1px solid ${cat.border}`,
                    transition: 'transform 0.3s ease, box-shadow 0.3s ease',
                    cursor: 'default',
                  }}
                  onMouseEnter={e => { e.currentTarget.style.transform = 'translateY(-4px)'; e.currentTarget.style.boxShadow = '0 8px 32px rgba(0,0,0,0.1)'; }}
                  onMouseLeave={e => { e.currentTarget.style.transform = 'translateY(0)'; e.currentTarget.style.boxShadow = '0 4px 16px rgba(0,0,0,0.06)'; }}
                  >
                    <div style={{ width: '52px', height: '52px', borderRadius: '14px', background: cat.bg, display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto 16px' }}>
                      <Icon size={24} style={{ color: cat.color }} />
                    </div>
                    <div style={{ fontSize: 'clamp(28px, 3vw, 36px)', fontWeight: 800, fontFamily: 'Poppins, sans-serif', color: cat.color, lineHeight: 1 }}>
                      <AnimatedCounter target={count} duration={1500} />
                    </div>
                    <div style={{ fontSize: '14px', color: '#64748b', fontFamily: 'Inter, sans-serif', marginTop: '8px', fontWeight: 500 }}>
                      {cat.label}
                    </div>
                    {/* Mini progress bar */}
                    <div className="idsea-membership-progress" style={{ paddingTop: '14px' }}>
                    <div style={{ height: '4px', borderRadius: '2px', background: cat.bg, overflow: 'hidden' }}>
                      <div style={{ height: '100%', borderRadius: '2px', background: cat.color, width: `${memberStats.total > 0 ? Math.min(100, Math.max(0, (count / memberStats.total) * 100)) : 0}%`, transition: 'width 2s ease' }} />
                    </div>
                    </div>
                  </div>
                );
              })}
            </div>
            {planLoadState==='loaded'&&unmatchedMembers>0&&<p style={{fontSize:'12px',color:'#64748b',marginTop:'16px'}}>Total includes {unmatchedMembers.toLocaleString()} registrations outside the current membership categories.</p>}
          </div>
        </section>
      )}

      {/* Corporate Members / Sponsors */}
      <section style={{ background: 'white', borderTop: '1px solid #e8edf2' }}>
        <div style={{ maxWidth: '1200px', margin: '0 auto', padding: '0 24px' }}>
          <SponsorCarousel fallbackHeading="Our Corporate Members" />
        </div>
      </section>

      {/* CTA Section */}
      <section style={{ background: '#0c3c60', padding: '80px 24px', textAlign: 'center' }}>
        <div style={{ maxWidth: '640px', margin: '0 auto' }}>
          <h2 style={{ fontFamily: 'Poppins, sans-serif', color: 'white', fontSize: 'clamp(24px, 3vw, 36px)', fontWeight: 700, marginBottom: '16px' }}>
            {pc?.cta_title || 'Join the IDSEA Community Today'}
          </h2>
          <p style={{ color: 'rgba(255,255,255,0.75)', fontSize: '15px', lineHeight: 1.7, marginBottom: '32px', fontFamily: 'Inter, sans-serif' }}>
            {pc?.cta_description || 'Become part of India\'s premier dairy science and entrepreneurship network. Connect, collaborate, and grow.'}
          </p>
          <div style={{ display: 'flex', gap: '14px', justifyContent: 'center', flexWrap: 'wrap' }}>
            <Link to={pc?.cta_button_link || '/apply'} data-testid="cta-apply-btn" style={{
              background: '#1e7a4d', color: 'white', textDecoration: 'none',
              padding: '14px 32px', borderRadius: '8px', fontWeight: 700,
              fontFamily: 'Poppins, sans-serif', fontSize: '15px', transition: 'background 0.2s ease'
            }}>{pc?.cta_button_text || 'Apply for Membership'}</Link>
            <Link to="/contact" style={{
              background: 'rgba(255,255,255,0.1)', color: 'white', textDecoration: 'none',
              padding: '14px 32px', borderRadius: '8px', fontWeight: 600,
              fontFamily: 'Poppins, sans-serif', fontSize: '15px', border: '1px solid rgba(255,255,255,0.3)'
            }}>Contact Us</Link>
          </div>
        </div>
      </section>

      <PublicFooter />
    </div>
  );
}
