import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { API } from '../../contexts/AuthContext';

const clean = v => String(v ?? '').trim();
const esc = v => clean(v).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const category = (m, plans) => {
  const key = m.membership_type || '';
  if (['student','students_membership'].includes(key)) return 'Student';
  return (plans.find(p => p.key === key)?.label || key.replace(/_/g,' ')).replace(/\bmembership\b/ig,'').trim().replace(/\b\w/g,c=>c.toUpperCase());
};
function address(m, choice) {
  const p=m.permanent_address || {}, c=m.contact_address || {};
  const has = a => Boolean(a.line1 || a.line2 || a.line3);
  const a = choice==='permanent' || m.contact_same_as_permanent || !has(c) ? p : c;
  return {lines:[a.line1,a.line2,a.line3,[a.district,a.state].filter(Boolean).join(', '),a.country || (m.country !== 'India' ? m.country : '')].map(clean).filter(Boolean),
    pin:clean(a.pincode), legacy:!has(a)?clean(m.address):''};
}
export default function MemberAddressPrint({members, plans, mode, onClose}) {
  const bulk=mode==='bulk';
  const [width,setWidth]=useState(bulk?210:220);
  const [height,setHeight]=useState(bulk?297:140);
  const [cols,setCols]=useState(bulk?2:1);
  const [rows,setRows]=useState(bulk?4:1);
  const [margin,setMargin]=useState(5);
  const [font,setFont]=useState(bulk?9:12);
  const [sender,setSender]=useState({name:'IDSEA',address:'',pin:'',phone:''});
  const [choice,setChoice]=useState('contact');
  const [guides,setGuides]=useState(bulk);
  const [message,setMessage]=useState('');
  const [loading,setLoading]=useState(true);
  useEffect(()=>{
    let active=true;
    axios.get(API+'/public/cms').then(r=>{
      if(active) setSender(s=>({...s,address:r.data?.contact_address||'',phone:r.data?.contact_phone||''}));
    }).catch(()=>{if(active)setMessage('Unable to load sender settings. Enter the verified IDSEA address and mobile.');})
      .finally(()=>{if(active)setLoading(false);});
    return ()=>{active=false;};
  },[]);
  const missing=members.filter(m=>{const a=address(m,choice);return (!a.lines.length&&!a.legacy)||!a.pin||!clean(m.phone);});
  const valid=Number.isFinite(width)&&Number.isFinite(height)&&width>=80&&width<=500&&height>=60&&height<=500&&margin>=0&&margin<=20&&Number.isInteger(cols)&&Number.isInteger(rows)&&cols>=1&&cols<=4&&rows>=1&&rows<=8&&font>=7&&font<=16&&(width-2*margin)/cols>=45&&(height-2*margin)/rows>=40;
  function print() {
    setMessage('');
    if(!valid||!clean(sender.name)||!clean(sender.address)||!clean(sender.phone)){setMessage('Enter a valid paper size and complete sender details.');return;}
    if(missing.length){setMessage('Some members have incomplete addresses, PIN codes or phone numbers. Review them before printing.');return;}
    const per=cols*rows;
    const label=m=>{
      const a=address(m,choice);
      const alt=[m.alternate_phone,m.alternate_mobile,m.secondary_phone].map(clean).filter(x=>x&&x!==clean(m.phone));
      return '<article><section class="from"><b>FROM: '+esc(sender.name)+'</b><div>'+esc(sender.address)+'</div>'+(sender.pin?'<div>PIN: '+esc(sender.pin)+'</div>':'')+'<div>Mob: '+esc(sender.phone)+'</div></section><section class="to"><b>TO:</b><div class="name">'+esc([m.prefix,m.name].filter(Boolean).join(' '))+' ('+esc(category(m,plans))+')</div>'+[...a.lines,a.legacy].filter(Boolean).map(l=>'<div>'+esc(l)+'</div>').join('')+'<div><b>PIN: '+esc(a.pin)+'</b></div><div><b>Mob: '+esc(m.phone)+'</b></div>'+[...new Set(alt)].map(n=>'<div>Alt: '+esc(n)+'</div>').join('')+'</section></article>';
    };
    const pages=[];
    for(let i=0;i<members.length;i+=per)pages.push('<main>'+members.slice(i,i+per).map(label).join('')+'</main>');
    const win=window.open('','_blank');
    if(!win){setMessage('Allow pop-ups for the print preview.');return;}
    win.opener=null;
    win.document.write('<!doctype html><html><head><meta charset="utf-8"><title>IDSEA Address Print</title><style>@page{size:'+width+'mm '+height+'mm;margin:0}*{box-sizing:border-box}body{margin:0;background:white;color:#000;font-family:Arial,sans-serif;font-size:'+font+'pt;line-height:1.14}main{width:'+width+'mm;height:'+height+'mm;padding:'+margin+'mm;display:grid;grid-template-columns:repeat('+cols+',minmax(0,1fr));grid-template-rows:repeat('+rows+',minmax(0,1fr));break-after:page}main:last-child{break-after:auto}article{padding:2mm;border:'+(guides?'0.25mm dashed #aaa':'0')+';min-width:0;overflow-wrap:anywhere;white-space:pre-line;display:flex;flex-direction:column;gap:2mm;overflow:hidden}.from{font-size:0.85em}.to{'+(bulk?'border-top:0.2mm solid #ccc;padding-top:1mm;':'align-self:flex-end;width:62%;margin-top:8mm;')+'}.name{font-weight:bold;font-size:1.08em}aside{padding:12px;background:#fff3cd;color:#442b00}@media print{aside{display:none}}</style></head><body><aside>Print at actual size (100%). Disable browser headers and footers. Review every label before printing. <button onclick="window.print()">Print / Save PDF</button></aside>'+pages.join('')+'</body></html>');
    win.document.close();
    win.requestAnimationFrame(()=>{if([...win.document.querySelectorAll('article')].some(el=>el.scrollHeight>el.clientHeight+1)){win.document.querySelector('aside').textContent='Some addresses exceed the label size. Close this preview and reduce font size or labels per sheet.';win.document.querySelectorAll('main').forEach(el=>el.remove());}});
  }
  const field=(title,value,setter,min,max)=><label style={{display:'grid',gap:4,fontSize:12}}>{title}<input type="number" min={min} max={max} value={value} onChange={e=>setter(Number(e.target.value))} className="form-input"/></label>;
  return <div style={{position:'fixed',inset:0,zIndex:10000,background:'#0007',display:'flex',alignItems:'center',justifyContent:'center',padding:12}}><div role="dialog" aria-label="Address print settings" style={{background:'white',borderRadius:12,padding:24,width:'100%',maxWidth:720,maxHeight:'90vh',overflow:'auto'}}>
    <h2 style={{color:'#0c3c60'}}>{bulk?'Bulk A4 address printing':'Individual envelope printing'}</h2>
    <p>{members.length} member(s) · {valid?Math.ceil(members.length/(cols*rows)):'—'} page(s)</p>
    <h3>Sender details</h3>
    {loading?<p>Loading IDSEA contact settings...</p>:null}
    {['name','address','pin','phone'].map(k=><label key={k} style={{display:'grid',gap:4,marginBottom:8}}>{({name:'From name',address:'Office address (include PIN if not entered separately)',pin:'PIN code',phone:'Mobile number'})[k]}<textarea rows={k==='address'?2:1} className="form-input" value={sender[k]} onChange={e=>setSender(s=>({...s,[k]:e.target.value}))}/></label>)}
    <label>Member address<select className="form-select" value={choice} onChange={e=>setChoice(e.target.value)}><option value="contact">Contact address (permanent fallback)</option><option value="permanent">Permanent address</option></select></label>
    <h3 style={{marginTop:16}}>Paper and layout</h3>
    <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(125px,1fr))',gap:8}}>{field('Width (mm)',width,setWidth,80,500)}{field('Height (mm)',height,setHeight,60,500)}{bulk&&field('Columns',cols,setCols,1,4)}{bulk&&field('Rows',rows,setRows,1,8)}{field('Margin (mm)',margin,setMargin,0,20)}{field('Font (pt)',font,setFont,7,16)}</div>
    <label style={{display:'block',marginTop:12}}><input type="checkbox" checked={guides} onChange={e=>setGuides(e.target.checked)}/> Show cutting guides</label>
    {missing.length>0&&<div role="alert" style={{color:'#92400e',marginTop:12}}>Incomplete mailing details: {missing.slice(0,10).map(m=>m.name).join(', ')}{missing.length>10?' and '+(missing.length-10)+' more':''}. Correct these member records or choose another selection.</div>}
    {message&&<p role="alert" style={{color:'#991b1b'}}>{message}</p>}
    <div style={{display:'flex',gap:10,justifyContent:'flex-end',marginTop:20}}><button className="btn-secondary" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={loading||!valid||!members.length||!!missing.length} onClick={print}>Preview & Print</button></div>
  </div></div>;
}
