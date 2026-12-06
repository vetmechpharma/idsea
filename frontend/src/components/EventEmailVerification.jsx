import React,{useState} from 'react';
import axios from 'axios';
const API=`${process.env.REACT_APP_BACKEND_URL}/api`;
export default function EventEmailVerification({eventId,purpose,onVerified}){
 const [email,setEmail]=useState(''),[memberId,setMemberId]=useState(''),[challenge,setChallenge]=useState(''),[code,setCode]=useState(''),[busy,setBusy]=useState(false),[message,setMessage]=useState(''),[error,setError]=useState('');
 const request=async()=>{if(busy)return;setBusy(true);setError('');setMessage('');try{const r=await axios.post(API+'/public/events/'+encodeURIComponent(eventId)+'/verification/request',{purpose,email:email.trim(),membership_id:memberId.trim()});setChallenge(r.data.challenge);setCode('');setMessage(r.data.message)}catch(e){setError(e.response?.data?.detail||'Unable to request code')}finally{setBusy(false)}};
 const confirm=async()=>{if(busy)return;setBusy(true);setError('');try{const r=await axios.post(API+'/public/events/'+encodeURIComponent(eventId)+'/verification/confirm',{challenge,code});onVerified(purpose==='waitlist'?{...r.data,email:email.trim()}:r.data)}catch(e){setError(e.response?.data?.detail||'Verification failed')}finally{setBusy(false)}};
 return <div style={{background:'#f8fafc',border:'1px solid #e2e8f0',borderRadius:10,padding:16,margin:'12px 0',textAlign:'left'}}>
 <h3 style={{color:'#0c3c60',marginTop:0}}>{purpose==='member'?'Verify your IDSEA membership':purpose==='waitlist'?'Verify email to join waiting list':'Resume existing registration'}</h3>
 <p style={{fontSize:13,color:'#64748b'}}>A one-time code will be sent to your email address.</p>
 {purpose==='member'&&<label className="form-group">Membership ID<input className="form-input" value={memberId} maxLength={100} disabled={!!challenge} onChange={e=>setMemberId(e.target.value)}/></label>}
 <label className="form-group">{purpose==='waitlist'?'Email address':'Registered email'}<input className="form-input" type="email" maxLength={254} value={email} disabled={!!challenge} onChange={e=>setEmail(e.target.value)}/></label>
 {challenge&&<label className="form-group">Six-digit verification code<input className="form-input" autoComplete="one-time-code" inputMode="numeric" maxLength={6} value={code} onChange={e=>setCode(e.target.value.replace(/[^0-9]/g,''))}/></label>}
 {message&&<p role="status" style={{fontSize:13}}>{message}</p>}{error&&<p role="alert" style={{color:'#b91c1c',fontSize:13}}>{error}</p>}
 <div className="conference-toolbar">
 {challenge?<><button type="button" className="btn-primary" disabled={busy||code.length!==6} onClick={confirm}>{busy?'Verifying…':'Verify code'}</button><button type="button" className="btn-secondary" disabled={busy} onClick={request}>Resend code</button><button type="button" className="btn-secondary" disabled={busy} onClick={()=>{setChallenge('');setCode('');setMessage('');setError('')}}>Change details</button></>:<button type="button" className="btn-primary" disabled={busy||!email.includes('@')||(purpose==='member'&&!memberId.trim())} onClick={request}>{busy?'Requesting…':'Send verification code'}</button>}
 </div></div>;
}
