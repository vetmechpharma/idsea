import React from 'react';
import { FileUpload } from './FileUpload';

export const MODULES = [
 ['registration','Online registration'],['payments','Online payments'],['international','International delegates'],
 ['abstracts','Abstract submission'],['review','Scientific review'],['programme','Scientific programme'],
 ['speakers','Speakers'],['delegate_cards','Digital delegate cards'],['attendance','QR attendance'],
 ['session_attendance','Session attendance'],['sponsors','Sponsors'],['exhibition','Exhibition'],
 ['accommodation','Accommodation'],['travel','Travel'],['food','Food coupons'],['kits','Kit distribution'],
 ['feedback','Feedback'],['certificates','Certificates'],['awards','Awards'],['proceedings','Proceedings'],
 ['finance','Financial accounts'],['streaming','Live streaming']
];
const activeKeys=['registration','sponsors','accommodation','travel','awards'];
export default function ConferenceConfig({form,setForm}) {
 const c=form.conference_config || {};
 const update=(key,value)=>setForm(f=>({...f,conference_config:{...(f.conference_config||{}),[key]:value}}));
 const field=(key,label,type='text')=><label key={key} className="form-group" style={{display:'block'}}><span className="form-label">{label}</span><input type={type} className="form-input" value={c[key]||''} onChange={e=>update(key,e.target.value)}/></label>;
 const select=(key,label,values)=><label className="form-group" style={{display:'block'}}><span className="form-label">{label}</span><select className="form-select" value={c[key]||''} onChange={e=>update(key,e.target.value)}><option value="">Not specified</option>{values.map(v=><option key={v} value={v}>{v}</option>)}</select></label>;
 return <div>
 <h3>Conference360 configuration</h3>
 <p style={{fontSize:13,color:'#64748b'}}>Existing registration fees, venue information, committee, sponsors, hotel options and event content remain in their current editors.</p>
 <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(220px,1fr))',gap:12}}>
 {field('short_name','Short name')}{field('event_type','Event type (custom)')}{select('mode','Event mode',['physical','virtual','hybrid'])}{select('level','Event level',['regional','national','international'])}
 {field('theme','Main theme')}{field('organizer','Organizing institution')}{field('collaborators','Collaborating institutions')}
 {field('slug','Public URL slug')}{field('registration_start','Registration opens (IST)','date')}{field('registration_end','Registration closes (IST, inclusive)','date')}
 {field('abstract_start','Abstract submission opens','date')}{field('abstract_end','Abstract submission closes','date')}
 </div>
 <label className="form-group" style={{display:'block'}}><span className="form-label">Additional venues / halls (one per line)</span><textarea className="form-input" rows={3} value={(c.venues||[]).join('\n')} onChange={e=>update('venues',e.target.value.split('\n'))}/></label>
 <h3>Branding and institutions</h3>
 <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(220px,1fr))',gap:12}}>
 {field('event_logo','Event logo URL')}{field('mobile_banner','Mobile banner URL')}{field('accent_color','Accent colour (#0c3c60)')}
 <FileUpload accept="image/*" label="Upload event logo" onUpload={url=>update('event_logo',url)}/>
 <FileUpload accept="image/*" label="Upload mobile banner" onUpload={url=>update('mobile_banner',url)}/>
 </div>
 {(c.institutions||[]).map((item,i)=><div key={i} className="admin-card" style={{marginBottom:8}}>
 {['name','logo','website'].map(k=><label key={k} style={{display:'block'}}>{k}<input className="form-input" value={item[k]||''} onChange={e=>update('institutions',c.institutions.map((x,j)=>j===i?{...x,[k]:e.target.value}:x))}/></label>)}
 <select className="form-select" value={item.type||'Organizing'} onChange={e=>update('institutions',c.institutions.map((x,j)=>j===i?{...x,type:e.target.value}:x))}><option>Organizing</option><option>Collaborating</option></select>
 <FileUpload accept="image/*" label="Upload institution logo" onUpload={url=>update('institutions',c.institutions.map((x,j)=>j===i?{...x,logo:url}:x))}/>
 <button type="button" className="btn-secondary" onClick={()=>update('institutions',c.institutions.filter((_,j)=>j!==i))}>Remove institution</button></div>)}
 <button type="button" className="btn-secondary" onClick={()=>update('institutions',[...(c.institutions||[]),{name:'',logo:'',website:'',type:'Organizing'}])}>Add institution</button>
 <h3>Module controls</h3>
 <p style={{fontSize:12,color:'#64748b'}}>Registration, sponsor, accommodation, travel and award presentation controls apply to existing public content. Other switches are planned configuration for later phases, not enabled features.</p>
 <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(240px,1fr))',gap:8}}>
 {MODULES.map(([key,label])=><label key={key} style={{display:'flex',gap:8,alignItems:'center',border:'1px solid #e2e8f0',padding:10,borderRadius:6}}><input type="checkbox" checked={c.modules?.[key]??activeKeys.includes(key)} onChange={e=>update('modules',{...(c.modules||{}),[key]:e.target.checked})}/><span>{label}{!activeKeys.includes(key)&&<small style={{display:'block',color:'#64748b'}}>Future module</small>}</span></label>)}
 </div>
 <h3 style={{marginTop:20}}>Event SEO and social sharing</h3>
 <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(220px,1fr))',gap:12}}>
 {field('seo_title','SEO title')}{field('seo_description','Meta description')}{field('seo_keywords','SEO keywords')}{field('og_title','Social title')}{field('og_description','Social description')}{field('og_image','Social image URL')}
 </div>
 <p style={{fontSize:12,color:'#64748b'}}>The existing event banner is used when no social image is configured. Existing event ID links remain valid.</p>
 </div>;
}
