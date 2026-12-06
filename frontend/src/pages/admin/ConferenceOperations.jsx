import React,{useEffect,useState} from 'react';
import axios from 'axios';
import {Link} from 'react-router-dom';
import {API} from '../../contexts/AuthContext';

export default function ConferenceOperations({eventId,canManagePayments}){
 const path=API+'/admin/events/'+encodeURIComponent(eventId);
 const [capacity,setCapacity]=useState(null),[limit,setLimit]=useState('0'),[enabled,setEnabled]=useState(false),[queue,setQueue]=useState([]),[queueTotal,setQueueTotal]=useState(0),[report,setReport]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const load=async()=>{const r=await axios.get(path+'/capacity');setCapacity(r.data.capacity);setLimit(String(r.data.capacity.limit));setEnabled(r.data.capacity.waitlist_enabled);setQueue(r.data.waitlist);setQueueTotal(r.data.waitlist_total)};
 useEffect(()=>{let active=true;axios.get(path+'/capacity').then(r=>{if(active){setCapacity(r.data.capacity);setLimit(String(r.data.capacity.limit));setEnabled(r.data.capacity.waitlist_enabled);setQueue(r.data.waitlist);setQueueTotal(r.data.waitlist_total)}}).catch(e=>{if(active)setError(e.response?.data?.detail||'Unable to load capacity')});return()=>{active=false}},[path]);
 const run=async fn=>{setBusy(true);setError('');try{await fn()}catch(e){setError(e.response?.data?.detail||'Operation failed')}finally{setBusy(false)}};
 const reportCsv=()=>{if(!report)return;const esc=v=>{let s=String(v??'');if(/^[=+@\-\t\r]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'};const rows=[['Delegate ID','Name','Currency','Expected','Recorded paid','Status','Review flags'],...report.rows.map(r=>[r.delegate_id,r.name,r.currency,r.expected,r.recorded_paid,r.status,r.flags.join('; ')])];const url=URL.createObjectURL(new Blob([rows.map(r=>r.map(esc).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download='event-reconciliation.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
 return <section className="c360-panel c360-management">
 <h3 style={{fontSize:16,fontWeight:700,color:'#0c3c60'}}>Capacity, waiting list &amp; payment operations</h3>
 {error&&<p role="alert" style={{color:'#b91c1c'}}>{error}</p>}
 {capacity&&<><p>{capacity.used} saved registrations · {capacity.limit?capacity.available+' seats available':'Unlimited capacity'}</p>
 <form onSubmit={e=>{e.preventDefault();run(async()=>{await axios.put(path+'/capacity',{limit:Number(limit),waitlist_enabled:enabled&&Number(limit)>0});await load()})}} className="conference-toolbar">
 <label>Delegate capacity (0 = unlimited)<input className="form-input" type="number" min="0" max="100000" step="1" required value={limit} onChange={e=>setLimit(e.target.value)}/></label>
 <label><input type="checkbox" disabled={!Number(limit)} checked={enabled&&Number(limit)>0} onChange={e=>setEnabled(e.target.checked)}/> Enable waiting list when full</label>
 <button className="btn-primary" disabled={busy}>Save capacity</button></form>
 <p>Pending and complimentary registrations count as seats. Additional guests are not counted separately. Waiting list does not reserve seats or collect payments.</p>
 <div className="c360-section-title"><h3>Waiting list ({queueTotal})</h3><button className="btn-secondary" disabled={busy} onClick={()=>run(load)}>Refresh</button></div>
 {queue.length?<div className="conference-table-scroll"><table className="admin-table"><thead><tr>{['Name','Email','Phone','Requested','Status'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{queue.map(r=><tr key={r.id}><td>{r.name}</td><td>{r.email}</td><td>{r.phone}</td><td>{r.created_at}</td><td><select aria-label={'Status for '+r.name} className="form-select" disabled={busy} value={r.status} onChange={e=>{const status=e.target.value;run(async()=>{await axios.put(path+'/waiting-list/'+r.id,{status});await load()})}}>{['waiting','contacted','closed'].map(v=><option key={v}>{v}</option>)}</select></td></tr>)}</tbody></table></div>:<p>No waiting-list requests.</p>}<small>First 500 requests in date order. Contact delegates manually; no automatic allocation or notification.</small></>}
 {canManagePayments&&<div style={{borderTop:'1px solid #e2e8f0',marginTop:18,paddingTop:14}}><div className="c360-section-title"><h3>Payment reconciliation</h3><div className="conference-toolbar"><button className="btn-secondary" disabled={busy} onClick={()=>run(async()=>{const r=await axios.get(path+'/reconciliation');setReport(r.data)})}>Run review</button>{report&&<button className="btn-secondary" onClick={reportCsv}>Export CSV</button>}</div></div>
 {report?<><p>{report.flagged} of {report.total} registrations flagged. {report.note}</p><div className="conference-table-scroll"><table className="admin-table"><thead><tr>{['Delegate','Currency','Expected','Recorded paid','Status','Review flags'].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{report.rows.map(r=><tr key={r.id}><td><Link to={'/admin/events/'+eventId+'/delegates/'+r.id}>{r.delegate_id||r.name||r.id}</Link></td><td>{r.currency}</td><td>{r.expected??'Invalid'}</td><td>{r.recorded_paid}</td><td>{r.status}</td><td>{r.flags.join('; ')||'No exception found'}</td></tr>)}</tbody></table></div></>:<p>Review recorded payments against saved registration amounts without changing records.</p>}</div>}
 </section>
}
