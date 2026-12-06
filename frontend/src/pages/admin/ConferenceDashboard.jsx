import React,{useEffect,useState} from 'react';
import axios from 'axios';
import {Link,useParams,useNavigate} from 'react-router-dom';
import {API,useAuth} from '../../contexts/AuthContext';
const choices=[['basic','Basic event settings'],['fees','Registration fees'],['details','Event page content'],['branding','Branding and institutions'],['accommodation','Accommodation'],['sponsors','Sponsorship packages'],['addons','Add-ons'],['modules','Module settings'],['seo','SEO settings'],['committee','Committee and contacts']];
export default function ConferenceDashboard(){
 const {eventId}=useParams(),{admin}=useAuth(),navigate=useNavigate();
 const [data,setData]=useState(null),[events,setEvents]=useState([]),[error,setError]=useState(''),[staff,setStaff]=useState(null),[selected,setSelected]=useState([]),[copy,setCopy]=useState(null),[busy,setBusy]=useState(false);
 useEffect(()=>{let live=true;setData(null);setError('');setStaff(null);setCopy(null);
 axios.get(API+'/admin/events/'+eventId+'/dashboard').then(r=>{if(live)setData(r.data)}).catch(e=>{if(live)setError(e.response?.data?.detail||'Unable to load dashboard')});
 axios.get(API+'/admin/events').then(r=>{if(live)setEvents(r.data)}).catch(()=>{});
 if(admin?.role==='super_admin')axios.get(API+'/admin/events/'+eventId+'/staff').then(r=>{if(live){setStaff(r.data.staff);setSelected(r.data.assigned)}}).catch(()=>{});
 return()=>{live=false};},[eventId,admin?.role]);
 const action=async(fn)=>{setBusy(true);setError('');try{await fn()}catch(e){setError(e.response?.data?.detail||'Operation failed')}finally{setBusy(false)}};
 if(!data)return <div><Link to="/admin/events">Back to events</Link><p>{error||'Loading event dashboard...'}</p></div>;
 const e=data.event,base='/admin/events/'+eventId,restricted=admin?.role==='conference_staff';
 const widgets=[['Registrations',data.registration_count,base+'/registrations','#2563eb'],['Paid delegates',data.paid_count,base+'/registrations','#15803d'],['Not paid',data.not_paid_count,base+'/registrations','#b45309'],['Accommodation requested',data.accommodation_count,base+'/registrations','#7c3aed'],['Sponsors',data.sponsor_count,restricted?null:'/admin/sponsors','#0369a1'],['Certificates issued',data.certificate_count,restricted?null:'/admin/certificates','#a16207']];
 return <div className="conference-admin-page conference-dashboard">
 <Link to="/admin/events">← All events</Link><h1 className="conference-dashboard-title" style={{color:'#0c3c60'}}>Conference360 · {e.title}</h1>
 <select className="form-select" value={eventId} onChange={ev=>navigate('/admin/events/'+ev.target.value+'/dashboard')}>{events.map(x=><option key={x.id} value={x.id}>{x.title}</option>)}</select>
 <p>{e.status} · {e.registration_enabled?'Registration open':'Registration closed'} · {e.date} · {e.venue}</p>
 {error&&<p role="alert" style={{color:'#b91c1c'}}>{error}</p>}
 <div className="conference-toolbar" style={{marginBottom:16}}><Link className="btn-secondary" to={base+'/preview'} target="_blank">Preview event</Link>{!restricted&&<><Link className="btn-secondary" to={base+'/details'}>Edit public content</Link><button className="btn-secondary" onClick={()=>setCopy(choices.map(c=>c[0]))}>Duplicate event</button></>}{e.is_visible!==false&&!['draft','archived'].includes(e.status)&&<Link className="btn-secondary" to={'/events/'+(e.conference_config?.slug||e.id)} target="_blank">Public page</Link>}</div>
 <div className="conference-kpi-grid">{widgets.map(([label,value,url,color])=>{const content=<><div style={{fontSize:28,fontWeight:700,color}}>{value}</div><div>{label}</div></>;return url?<Link key={label} to={url} className="admin-card conference-kpi" style={{textDecoration:'none',color:'#111827'}}>{content}</Link>:<div key={label} className="admin-card conference-kpi">{content}</div>})}</div>
 <div className="admin-card" style={{marginTop:16}}><h3>Recorded paid transactions by currency</h3>{data.payment_totals.length?data.payment_totals.map(x=><p key={x._id||'unknown'}>{x._id||'Unspecified currency'}: {Number(x.amount||0).toLocaleString('en-IN')}</p>):<p>No linked paid transactions found.</p>}<small>Only payment records explicitly linked to this event; not a reconciled ledger.</small></div>
 <div className="admin-card" style={{marginTop:16}}><h3>Registration categories</h3>{data.categories.map(x=><p key={x._id||'unknown'}>{x._id||'Unspecified'}: {x.count}</p>)}</div>
 {staff&&<div className="admin-card" style={{marginTop:16}}><h3>Assigned conference staff</h3><p>Create Conference Staff accounts in Admin Users. They can view and export assigned event registrations only.</p>{staff.length===0&&<p>No conference staff accounts yet.</p>}{staff.map(x=><label key={x.id} style={{display:'block',margin:8}}><input type="checkbox" checked={selected.includes(x.id)} onChange={ev=>setSelected(old=>ev.target.checked?[...old,x.id]:old.filter(id=>id!==x.id))}/> {x.username} ({x.email})</label>)}<button disabled={busy} className="btn-primary" onClick={()=>action(async()=>{await axios.put(API+base+'/staff',{ids:selected});alert('Staff saved')})}>Save assignments</button></div>}
 <div className="admin-card" style={{marginTop:16}}><h3>Lifecycle history</h3>{!data.history.length&&<p>No recorded status changes yet.</p>}{data.history.slice().reverse().map((h,i)=><p key={i}>{h.from} → {h.to} · {h.by} · {h.at}</p>)}</div>
 {copy&&<div className="admin-card" style={{marginTop:16}}><h3>Duplicate as draft</h3>{choices.map(([k,label])=><label key={k} style={{display:'block',margin:6}}><input type="checkbox" checked={copy.includes(k)} onChange={ev=>setCopy(old=>ev.target.checked?[...old,k]:old.filter(x=>x!==k))}/> {label}</label>)}<p>Dates, URL slug, staff and transactions are not copied.</p><button className="btn-secondary" onClick={()=>setCopy(null)}>Cancel</button> <button className="btn-primary" disabled={busy} onClick={()=>action(async()=>{const r=await axios.post(API+base+'/duplicate',{sections:copy});navigate('/admin/events/'+r.data.id+'/dashboard')})}>Create draft copy</button></div>}
 </div>;
}
