import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { Link } from 'react-router-dom';
import PublicNavbar from '../../components/public/PublicNavbar';
import PublicFooter from '../../components/public/PublicFooter';
import PaymentPage from '../../components/PaymentPage';
import MembershipApplyPage from './MembershipApplyPage';
import { isInternationalPlan } from '../../studentMembership';

const api = process.env.REACT_APP_BACKEND_URL + '/api/public/';
const panel = {background:'white', border:'1px solid #dae6ef', borderRadius:16, padding:'clamp(16px,4vw,32px)', marginTop:16};
const amount = n => Number(n).toLocaleString('en-IN');

export default function MembershipUpgradePage() {
  const [access,setAccess] = useState(() => new URLSearchParams(window.location.hash.slice(1)).get('access') || '');
  const [email,setEmail] = useState('');
  const [member,setMember] = useState(null);
  const [busy,setBusy] = useState(Boolean(access));
  const [message,setMessage] = useState('');
  const [currency,setCurrency] = useState('');
  const [kind,setKind] = useState('');
  const [utr,setUtr] = useState('');
  const [settings,setSettings] = useState({});
  const [refresh,setRefresh] = useState(0);

  useEffect(() => {
    if (!access) return;
    window.history.replaceState(window.history.state,'',window.location.pathname);
    let active = true;
    axios.post(api+'membership-lookup',{access}).then(({data})=>{
      if(active) setMember(data);
    }).catch(()=>{if(active){setAccess('');setMember(null);setMessage('The link has expired or the plan is unavailable. Request a new link or contact IDSEA.');}})
      .finally(()=>{if(active)setBusy(false);});
    axios.get(api+'payment-settings').then(r=>{if(active)setSettings(r.data);}).catch(()=>{});
    return ()=>{active=false;};
  },[access,refresh]);

  async function submit(e) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    try {
      const {data} = member ? await axios.post(api+'membership-upgrade',{access,kind,utr_number:utr})
        : await axios.post(api+'member-access',{email});
      setMessage(data.message);
      if(member){setMember({...member,request_pending:true});setKind('');}
    } catch(err){setMessage(String(err.response?.data?.detail || 'Please try again.'));}
    finally{setBusy(false);}
  }
  if(member?.needs_details) return <MembershipApplyPage recovery={{member,access}} onCompleted={()=>{
    setMessage('Application details saved for review.');setBusy(true);setMember(null);setRefresh(n=>n+1);
  }}/>;
  const plan=member?.plan;
  const fees=plan ? [['INR',plan.fee_inr],['USD',isInternationalPlan(plan.key,plan) ? plan.fee_usd : 0]].filter(([,v])=>v>0) : [];
  const target=kind==='upgrade'?member?.academic:plan;
  const canPay=member && !member.event_billing && ['pending','rejected','failed'].includes(member.payment_status)
    && ['pending','hold'].includes(member.status);
  return <><PublicNavbar/><main style={{background:'#f5f9fc',minHeight:'85vh',padding:'180px 16px 60px',color:'#0c3c60'}}>
    <div style={{maxWidth:700,margin:'auto'}}>
      <h1>Manage membership</h1>
      {message && <p role="status" style={panel}>{message}</p>}
      {busy && <p role="status">Please wait…</p>}
      {!member && !access && <form style={panel} onSubmit={submit}>
        <p>Resume a payment, replace a document, renew your membership or upgrade from student membership.</p>
        <label>Registered email<input required type="email" value={email} onChange={e=>setEmail(e.target.value)} className="form-input"/></label>
        <button disabled={busy} style={{margin:'16px 0'}} className="btn-primary">Email my private link</button>
        <p>New to IDSEA? <Link to="/apply">Apply for membership</Link></p>
      </form>}
      {member && <><section style={panel}>
        <h2>{member.name}</h2><p>{plan.label} · {member.membership_id || 'Application'} · {member.status}</p>
        <p>Payment · {member.payment_status?.replaceAll('_',' ')}</p>
        {member.validity_end && <p>Valid through {new Date(member.validity_end).toLocaleDateString('en-IN')}</p>}
        {member.event_billing && <p>Your membership fee is included in your event registration. Use the event page to resume any unpaid balance.</p>}
        <button className="btn-secondary" onClick={()=>{setAccess('');setMember(null);setMessage('');setKind('');setCurrency('');setUtr('');}}>Close session</button>
      </section>
      {canPay && <section style={panel}><h2>Resume payment</h2>
        {!fees.length && <p>Please contact IDSEA to confirm the fee.</p>}
        {fees.map(([code,v])=><button key={code} className="btn-secondary" onClick={()=>setCurrency(code)} style={{marginRight:8}}>{code} {amount(v)}</button>)}
        {currency && <PaymentPage key={currency} name={member.name} phone={member.phone} email={member.email}
          memberId={member.id} membershipType={member.membership_type} purpose="membership" currency={currency}
          isInternational={currency==='USD'} amount={Number(currency==='USD'?plan.fee_usd:plan.fee_inr)}
          onSuccess={()=>{setCurrency('');setMember(null);setBusy(true);setRefresh(n=>n+1);}}/>}
      </section>}
      {member.request_pending ? <p style={panel}>Your request is awaiting administrator review.</p> :
        (member.can_renew || member.can_upgrade) && <section style={panel}>
          {member.can_upgrade && <button className="btn-secondary" onClick={()=>setKind('upgrade')}>Upgrade to {member.academic.label}</button>}
          {member.can_renew && <button className="btn-secondary" onClick={()=>setKind('renewal')}>Renew for {plan.validity_months} months</button>}
          {kind && (target.fee_inr>0 ? <form onSubmit={submit}>
            <h3>{target.label} · ₹{amount(target.fee_inr)}</h3>
            <p>Pay once using the IDSEA details below. An administrator will verify your reference before updating membership.</p>
            {settings.upi_ids?.map(u=><p key={u.upi_id}>UPI · {u.upi_id}</p>)}
            {settings.bank_accounts?.map(b=><p key={b.account_no}>{b.bank_name} · {b.holder_name} · {b.account_no} · IFSC {b.ifsc}</p>)}
            {!settings.upi_ids?.length && !settings.bank_accounts?.length && <p>Contact IDSEA for payment instructions.</p>}
            <label>Transaction reference / UTR<input className="form-input" required value={utr} onChange={e=>setUtr(e.target.value)}/></label>
            <button className="btn-primary" disabled={busy || !utr.trim()}>Submit for verification</button>
          </form> : <p>Contact IDSEA for a fee in your currency.</p>)}
        </section>}
      </>}
    </div></main><PublicFooter/></>;
}
