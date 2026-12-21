import React,{useEffect,useState} from 'react';
import axios from 'axios';
import ConferenceOperations from './ConferenceOperations';
import { ArrowLeft, ArrowUpRight, Users, CheckCircle2, Gift, Clock, BedDouble, Handshake, Award, CalendarDays, MapPin, Eye, Copy, Pencil, Globe, Wallet, BarChart3, PieChart, Layers, RefreshCw, UserCog, History } from 'lucide-react';
import {Link,useParams,useNavigate} from 'react-router-dom';
import {API,useAuth} from '../../contexts/AuthContext';
const choices=[['basic','Basic event settings'],['fees','Registration fees'],['details','Event page content'],['branding','Branding and institutions'],['accommodation','Accommodation'],['sponsors','Sponsorship packages'],['addons','Add-ons'],['modules','Module settings'],['seo','SEO settings'],['committee','Committee and contacts']];
export default function ConferenceDashboard(){
 const {eventId}=useParams(),{admin}=useAuth(),navigate=useNavigate();
 const [data,setData]=useState(null),[events,setEvents]=useState([]),[error,setError]=useState(''),[staff,setStaff]=useState(null),[selected,setSelected]=useState([]),[copy,setCopy]=useState(null),[busy,setBusy]=useState(false),[permissions,setPermissions]=useState({}),[refresh,setRefresh]=useState(0);
 useEffect(()=>{let live=true;setData(null);setError('');setStaff(null);setCopy(null);
 axios.get(API+'/admin/events/'+eventId+'/dashboard').then(r=>{if(live)setData(r.data)}).catch(e=>{if(live)setError(e.response?.data?.detail||'Unable to load dashboard')});
 axios.get(API+'/admin/events').then(r=>{if(live)setEvents(r.data)}).catch(()=>{});
 if(admin?.role==='super_admin')axios.get(API+'/admin/events/'+eventId+'/staff').then(r=>{if(live){setStaff(r.data.staff);setSelected(r.data.assigned);setPermissions(r.data.permissions||{})}}).catch(()=>{});
 return()=>{live=false};},[eventId,admin?.role,refresh]);
 const action=async(fn)=>{setBusy(true);setError('');try{await fn()}catch(e){setError(e.response?.data?.detail||'Operation failed')}finally{setBusy(false)}};
 if(!data)return <div className="c360-dashboard"><Link className="c360-back" to="/admin/events"><ArrowLeft size={15}/> All events</Link><div className="c360-panel c360-empty" role="status"><strong>{error||'Loading event dashboard…'}</strong>{error&&<button className="btn-secondary" onClick={()=>setRefresh(v=>v+1)}>Retry</button>}</div></div>;
 const e=data.event,base='/admin/events/'+eventId,restricted=admin?.role==='conference_staff';
 const widgets=[
  ['Registrations',data.registration_count,base+'/registrations','#2563eb','#eff6ff',Users],
  ['Paid delegates',data.paid_count,base+'/registrations','#15803d','#f0fdf4',CheckCircle2],
  ['Complimentary',data.complimentary_count||0,base+'/registrations','#7c3aed','#f5f3ff',Gift],
  ['Not paid',data.not_paid_count,base+'/registrations','#b45309','#fffbeb',Clock],
  ['Accommodation requested',data.accommodation_count,base+'/registrations','#0f766e','#f0fdfa',BedDouble],
  ['Sponsors',data.sponsor_count,restricted?null:'/admin/sponsors','#0369a1','#f0f9ff',Handshake],
  ['Certificates issued',data.certificate_count,restricted?null:'/admin/certificates','#a16207','#fefce8',Award]
 ];
 const payments=data.payment_totals||[],trend=(data.trend||[]).slice(-30),plans=data.member_plan_counts||[],categories=data.categories||[];
 const peak=Math.max(1,...trend.map(t=>Number(t.count)||0));
 const fmt=v=>Number(v||0).toLocaleString('en-IN');
 const breakdown=(rows,label)=>{const max=Math.max(1,...rows.map(x=>Number(x.count)||0));return <div className="c360-breakdown">{rows.map((x,i)=><div key={x._id??i}><div className="c360-breakdown-label"><span>{label(x)}</span><strong>{fmt(x.count)}</strong></div><div className="c360-track"><div style={{width:Math.min(100,Math.max(0,(Number(x.count)||0)/max*100))+'%',background:['#2563eb','#0f766e','#7c3aed','#d97706'][i%4]}}/></div></div>)}</div>};
 const empty=(Icon,title,detail)=><div className="c360-empty"><Icon size={25} aria-hidden="true"/><strong>{title}</strong><span>{detail}</span></div>;
 return <div className="conference-admin-page conference-dashboard c360-dashboard">
 <Link className="c360-back" to="/admin/events"><ArrowLeft size={15}/> All events</Link>
 <header className="c360-hero">
  <div className="c360-hero-main">
   <div className="c360-eyebrow">CONFERENCE360 / EVENT MANAGEMENT</div>
   <h1>{e.title}</h1>
   <div className="c360-status-row"><span className="c360-status">{String(e.status||'unknown').replace(/_/g,' ')}</span><span className={'c360-status '+(e.registration_enabled?'c360-open':'c360-closed')}>{e.registration_enabled?'Registration open':'Registration closed'}</span></div>
   <div className="c360-meta"><span><CalendarDays size={16}/>{e.date||'Date not set'}{e.end_date&&e.end_date!==e.date?' – '+e.end_date:''}</span><span><MapPin size={16}/>{e.venue||'Venue not set'}</span></div>
  </div>
  <div className="c360-switch"><label htmlFor="c360-event">Switch event</label><select id="c360-event" className="form-select" value={eventId} onChange={ev=>navigate('/admin/events/'+ev.target.value+'/dashboard')}>{!events.some(x=>x.id===eventId)&&<option value={eventId}>{e.title}</option>}{events.map(x=><option key={x.id} value={x.id}>{x.title}</option>)}</select></div>
 </header>
 {error&&<p role="alert" className="c360-alert">{error}</p>}
 <section className="c360-actions" aria-label="Event management actions">
  <div className="c360-section-title"><h2>Quick actions</h2><button type="button" className="c360-refresh" onClick={()=>setRefresh(v=>v+1)}><RefreshCw size={14}/> Refresh data</button></div>
  <div className="conference-toolbar c360-toolbar">
   {(!restricted||data.permissions?.includes('registrations'))&&<Link className="btn-primary" to={base+'/registrations'}><Users size={16}/> Registrations</Link>}
   {(!restricted||data.permissions?.includes("preview"))&&<Link className="btn-secondary" to={base+'/preview'} target="_blank"><Eye size={16}/> Preview event</Link>}
   {!restricted&&<><Link className="btn-secondary" to={base+'/offers'}><Gift size={16}/> Coupons, Complimentary &amp; Groups</Link><Link className="btn-secondary" to={base+'/details'}><Pencil size={16}/> Edit public content</Link><button className="btn-secondary" onClick={()=>setCopy(choices.map(c=>c[0]))}><Copy size={16}/> Duplicate event</button></>}
   {e.is_visible!==false&&!['draft','archived'].includes(e.status)&&<Link className="btn-secondary" to={'/events/'+(e.conference_config?.slug||e.id)} target="_blank"><Globe size={16}/> Public page <ArrowUpRight size={13}/></Link>}
  </div>
 </section>
 <section aria-label="Event overview">
  <div className="c360-section-title"><h2>Event overview</h2><span>Selected event totals</span></div>
  <div className="c360-kpis">{widgets.map(([label,value,url,color,bg,Icon])=>{const clickable=url&&(!restricted||data.permissions?.includes('registrations'));const content=<><div className="c360-kpi-top"><span className="c360-icon" style={{color,background:bg}}><Icon size={20}/></span>{clickable&&<ArrowUpRight size={15} className="c360-kpi-arrow"/>}</div><strong className="c360-number" style={{color}}>{fmt(value)}</strong><span className="c360-kpi-label">{label}</span></>;const style={borderTopColor:color};return clickable?<Link key={label} to={url} className="c360-kpi" style={style}>{content}</Link>:<div key={label} className="c360-kpi" style={style}>{content}</div>})}</div>
 </section>
 <div className="c360-section-title"><h2>Registration &amp; payment analytics</h2><span>Event-linked records only</span></div>
 <div className="c360-analytics">
  <section className="c360-panel"><div className="c360-panel-head"><span className="c360-icon c360-blue"><BarChart3 size={19}/></span><div><h3>Daily registration trend</h3><p>Latest 30 recorded dates</p></div></div>
   {!trend.length?empty(BarChart3,'No dated registrations','Registration activity will appear here.'): <div className="c360-trend" role="group" aria-label="Daily registration counts">{trend.map((t,i)=><div className="c360-trend-row" key={t._id??i}><small>{t._id}</small><div className="c360-track"><div style={{width:Math.max(0,Math.min(100,(Number(t.count)||0)/peak*100))+'%',background:'#2563eb'}}/></div><strong>{fmt(t.count)}</strong></div>)}</div>}
  </section>
  <section className="c360-panel"><div className="c360-panel-head"><span className="c360-icon c360-green"><Wallet size={19}/></span><div><h3>Recorded paid transactions</h3><p>Amounts grouped by currency</p></div></div>
   {!payments.length?empty(Wallet,'No linked paid transactions','Payments linked to this event will appear here.'): <div className="c360-payment-list">{payments.map((x,i)=><div key={x._id??i}><span>{x._id||'Unspecified currency'}</span><strong>{fmt(x.amount)}</strong></div>)}</div>}
   <p className="c360-note">Only explicitly linked payment records; not a reconciled ledger. Currencies are not combined.</p>
  </section>
  <section className="c360-panel"><div className="c360-panel-head"><span className="c360-icon c360-purple"><PieChart size={19}/></span><div><h3>Membership plan breakdown</h3><p>Linked member registrations by plan</p></div></div>{!plans.length?empty(PieChart,'No linked member registrations','Membership plans will appear when linked.'):breakdown(plans,p=>p.label||p._id||'Unspecified')}</section>
  <section className="c360-panel"><div className="c360-panel-head"><span className="c360-icon c360-amber"><Layers size={19}/></span><div><h3>Registration categories</h3><p>Delegate distribution by category</p></div></div>{!categories.length?empty(Layers,'No registration categories','Category counts will appear after registration.'):breakdown(categories,x=>x._id||'Unspecified')}</section>
 </div>
 {!restricted&&<ConferenceOperations key={eventId} eventId={eventId} canManagePayments={admin?.role==='super_admin'||admin?.role==='admin'||admin?.permissions?.includes('payments')}/>}
 {staff&&<div className="c360-panel c360-management"><div className="c360-panel-head"><span className="c360-icon c360-blue"><UserCog size={19}/></span><div><h3>Assigned conference staff</h3><p>Access and permissions</p></div></div><p>Create Conference Staff accounts in Admin Users. Assign dashboard access, preview, registration viewing and exports separately.</p>{staff.length===0&&<p>No conference staff accounts yet.</p>}{staff.map(x=><div key={x.id} style={{borderBottom:'1px solid #e2e8f0',padding:'10px 0'}}><label><input type="checkbox" checked={selected.includes(x.id)} onChange={ev=>setSelected(old=>ev.target.checked?[...old,x.id]:old.filter(id=>id!==x.id))}/> {x.username} ({x.email})</label>{selected.includes(x.id)&&<div className="conference-toolbar" style={{marginTop:8}}>{[['preview','Draft preview'],['registrations','View registrations'],['export','Export reports']].map(([key,label])=><label key={key}><input type="checkbox" checked={(permissions[x.id]||['view','preview','registrations','export']).includes(key)} onChange={ev=>setPermissions(old=>({...old,[x.id]:ev.target.checked?[...(old[x.id]||['view','preview','registrations','export']),key]:(old[x.id]||['view','preview','registrations','export']).filter(p=>p!==key)}))}/> {label}</label>)}</div>}</div>)}<button disabled={busy} className="btn-primary" onClick={()=>action(async()=>{await axios.put(API+base+'/staff',{ids:selected,permissions:Object.fromEntries(selected.map(id=>[id,permissions[id]||['view','preview','registrations','export']]))});alert('Staff saved')})}>Save assignments</button></div>}
 <div className="c360-panel c360-management"><div className="c360-panel-head"><span className="c360-icon c360-purple"><History size={19}/></span><div><h3>Lifecycle history</h3><p>Event status changes</p></div></div>{!(data.history||[]).length&&<p>No recorded status changes yet.</p>}{(data.history||[]).slice().reverse().map((h,i)=><p key={i}>{h.from} → {h.to} · {h.by} · {h.at}{h.reason?' · '+h.reason:''}</p>)}</div>
 {copy&&<div className="c360-panel c360-management"><div className="c360-panel-head"><span className="c360-icon c360-blue"><Copy size={19}/></span><div><h3>Duplicate as draft</h3><p>Choose sections to copy</p></div></div>{choices.map(([k,label])=><label key={k} style={{display:'block',margin:6}}><input type="checkbox" checked={copy.includes(k)} onChange={ev=>setCopy(old=>ev.target.checked?[...old,k]:old.filter(x=>x!==k))}/> {label}</label>)}<p>Dates, URL slug, staff and transactions are not copied.</p><button className="btn-secondary" onClick={()=>setCopy(null)}>Cancel</button> <button className="btn-primary" disabled={busy} onClick={()=>action(async()=>{const r=await axios.post(API+base+'/duplicate',{sections:copy});navigate('/admin/events/'+r.data.id+'/dashboard')})}>Create draft copy</button></div>}
 </div>;
}
