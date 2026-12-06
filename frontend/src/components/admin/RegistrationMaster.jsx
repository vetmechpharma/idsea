import React,{useEffect,useState} from 'react';
import axios from 'axios';
const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const defaults=[['member','IDSEA Member'],['non_member','Non-Member'],['student','Student / JRF / SRF / RA / Retired'],['international','International Delegate']];
export default function RegistrationMaster({form,setForm}){
 const master=form.registration_master||{}, fields=master.fields||[], categories=master.categories||{};
 const [plans,setPlans]=useState([]),[planError,setPlanError]=useState('');
 useEffect(()=>{let active=true;axios.get(API+'/public/membership-plans').then(r=>{if(active)setPlans(r.data||[])}).catch(()=>{if(active)setPlanError('Unable to load membership plans. Reopen this tab to retry.')});return()=>{active=false};},[]);
 const update=(key,value)=>setForm(f=>({...f,registration_master:{...(f.registration_master||{}),[key]:value}}));
 const category=(key,change)=>update('categories',{...categories,[key]:{...categories[key],...change}});
 const edit=(i,change)=>update('fields',fields.map((x,j)=>i===j?{...x,...change}:x));
 const move=(i,offset)=>{const next=[...fields],j=i+offset;if(j<0||j>=next.length)return;[next[i],next[j]]=[next[j],next[i]];update('fields',next)};
 const add=()=>{let n=1;while(fields.some(f=>f.key==='field_'+n))n++;update('fields',[...fields,{key:'field_'+n,label:'',type:'text',required:false,options:[]}])};
 return <div className="conference-admin-page">
 <h3>Registration categories</h3><p>Customize labels and availability of the existing categories. Pricing and eligibility continue to use their existing category keys.</p>
 {defaults.map(([key,label])=><div key={key} className="admin-card" style={{marginBottom:8}}><label><input type="checkbox" checked={categories[key]?.enabled!==false} onChange={e=>category(key,{enabled:e.target.checked})}/> Enabled</label><label style={{display:'block'}}>Category label<input className="form-input" maxLength={120} value={categories[key]?.label??label} onChange={e=>category(key,{label:e.target.value})}/></label><small>Fee key: {key}</small></div>)}
 <h3>Custom event categories</h3><p>Add independent non-member categories, for example Workshop Delegate, Sponsor Delegate or Invited Guest. Configure their event fees in Fee Tiers.</p>
 {Object.entries(categories).filter(([key])=>key.startsWith('custom_')).map(([key,c])=><div key={key} className="admin-card" style={{marginBottom:8}}><label><input type="checkbox" checked={c.enabled!==false} onChange={e=>category(key,{enabled:e.target.checked})}/> Enabled</label><label style={{display:'block'}}>Category name<input className="form-input" maxLength={120} value={c.label||''} onChange={e=>category(key,{label:e.target.value})}/></label><small>Stable category key: {key} · INR</small></div>)}
 <button type="button" className="btn-secondary" disabled={Object.keys(categories).length>=50} onClick={()=>{let i=1;while(categories['custom_'+i])i++;category('custom_'+i,{label:'New delegate category',enabled:false})}}>Add event category</button>
 <h3>Linked IDSEA membership plans</h3><p>Active membership plans automatically appear here. New plans are eligible by default and inherit the common IDSEA Member event fee unless a plan-specific override is configured in Fee Tiers. Turn off individual plans only if this event excludes them.</p>
 {planError&&<p role="alert">{planError}</p>}
 {plans.map(p=><label key={p.key} style={{display:'flex',gap:8,alignItems:'center',padding:10,borderBottom:'1px solid #e2e8f0'}}><input type="checkbox" checked={master.member_plans?.[p.key]?.enabled!==false} onChange={e=>update('member_plans',{...(master.member_plans||{}),[p.key]:{enabled:e.target.checked}})}/>{p.label||p.key}</label>)}
 <h3>Additional registration questions</h3><p>Standard contact, membership and eligibility fields remain unchanged. Do not collect passwords, payment details or sensitive identity numbers in custom questions.</p>
 {fields.map((f,i)=><div key={f.key} className="admin-card" style={{marginBottom:10}}><div style={{display:'grid',gridTemplateColumns:'1fr 1fr',gap:10}}><label>Question<input className="form-input" maxLength={120} value={f.label} onChange={e=>edit(i,{label:e.target.value})}/></label><label>Field type<select className="form-input" value={f.type} onChange={e=>edit(i,{type:e.target.value,options:[]})}>{['text','textarea','select','checkbox','date','number'].map(t=><option key={t}>{t}</option>)}</select></label></div>
 {f.type==='select'&&<label>Options (one per line)<textarea className="form-input" value={(f.options||[]).join('\n')} onChange={e=>edit(i,{options:e.target.value.split('\n')})}/></label>}
 <label><input type="checkbox" checked={!!f.required} onChange={e=>edit(i,{required:e.target.checked})}/> Required</label>
 <div className="conference-toolbar" style={{marginTop:8}}><button type="button" className="btn-secondary" disabled={i===0} onClick={()=>move(i,-1)}>Move up</button><button type="button" className="btn-secondary" disabled={i===fields.length-1} onClick={()=>move(i,1)}>Move down</button><button type="button" className="btn-secondary" onClick={()=>update('fields',fields.filter((_,j)=>i!==j))}>Remove question</button></div></div>)}
 <button type="button" className="btn-primary" disabled={fields.length>=30} onClick={add}>Add question</button><p><small>Previously collected answers remain in registration records even after editing the form.</small></p>
 </div>;
}
