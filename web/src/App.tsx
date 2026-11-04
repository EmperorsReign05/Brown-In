import React, { useEffect, useState } from 'react';
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';

const API = 'http://localhost:8000';

export default function App() {
  const [dark, setDark] = useState(false);
  const [state, setState] = useState<any>(null);
  const [proposal, setProposal] = useState<any>(null);
  const [receipts, setReceipts] = useState<any[]>([]);

  useEffect(() => {
    const load = async () => {
      const s = await fetch(`${API}/events/E-001/state`).then(r=>r.json()).catch(()=>({status:'draft',relief_kw:0}));
      setState(s);
      const p = await fetch(`${API}/events/E-001/proposal`).then(r=>r.json()).catch(()=>null);
      setProposal(p);
      const r = await fetch(`${API}/receipts`).then(r=>r.json()).catch(()=>({receipts:[]}));
      setReceipts(r.receipts||[]);
    };
    load(); const t=setInterval(load,5000); return ()=>clearInterval(t);
  }, []);

  const t = dark ? darkTheme : lightTheme;
  return (
    <div style={{...t.root}}>
      <header style={{display:'flex',justifyContent:'space-between',alignItems:'center',marginBottom:24}}>
        <h1 style={{margin:0,fontSize:20,fontWeight:600}}>BrownIn — DISCOM Dashboard</h1>
        <button onClick={()=>setDark(!dark)} style={t.toggle}>{dark?'Light mode':'Dark mode'}</button>
      </header>

      <section style={{display:'grid',gridTemplateColumns:'repeat(3,1fr)',gap:16,marginBottom:24}}>
        <Card t={t} title="Forecast deficit" value="30 kW" />
        <Card t={t} title="Status" value={state?.status ?? 'draft'} />
        <Card t={t} title="Relief" value={`${state?.relief_kw ?? 0} kW`} />
      </section>

      <section style={{display:'grid',gridTemplateColumns:'2fr 1fr',gap:16,marginBottom:24}}>
        <Panel t={t} title="Live relief vs deficit">
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={[{t:0,relief:0,deficit:30},{t:1,relief:29.8,deficit:30}]}>
              <XAxis dataKey="t" stroke={t.muted}/><YAxis stroke={t.muted}/>
              <Tooltip/><Line type="monotone" dataKey="relief" stroke="#16a34a" strokeWidth={2}/>
              <Line type="monotone" dataKey="deficit" stroke="#dc2626" strokeWidth={2}/>
            </LineChart>
          </ResponsiveContainer>
        </Panel>
        <Panel t={t} title="Actions">
          <button style={t.btnPrimary}>Approve</button>
          <button style={t.btnDanger}>Abort</button>
        </Panel>
      </section>

      {proposal && (
        <Panel t={t} title="Proposal">
          <div style={{display:'grid',gridTemplateColumns:'repeat(4,1fr)',gap:12}}>
            <Stat t={t} label="Homes" value={proposal.homes}/>
            <Stat t={t} label="Target kW" value={proposal.target_kw}/>
            <Stat t={t} label="Expected relief" value={proposal.expected_relief_kw}/>
            <Stat t={t} label="Status" value={proposal.status}/>
          </div>
        </Panel>
      )}

      <Panel t={t} title="Receipts">
        <table style={{width:'100%',borderCollapse:'collapse',fontSize:13}}>
          <thead><tr><th style={t.th}>Dispatch</th><th style={t.th}>kWh shifted</th><th style={t.th}>Minutes</th><th style={t.th}>SOC before</th><th style={t.th}>SOC after</th></tr></thead>
          <tbody>
            {receipts.length===0 && <tr><td style={t.td} colSpan={5}>No receipts yet</td></tr>}
            {receipts.map((r:any,i:number)=>(
              <tr key={i}><td style={t.td}>{r.dispatch_id}</td><td style={t.td}>{r.kwh_shifted}</td><td style={t.td}>{r.minutes}</td><td style={t.td}>{r.soc_before}</td><td style={t.td}>{r.soc_after}</td></tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </div>
  );
}

const lightTheme:any = {
  root:{fontFamily:'Inter,system-ui,sans-serif',background:'#f7f9fc',color:'#1a2332',minHeight:'100vh',padding:24},
  toggle:{background:'#1a2332',color:'#fff',border:'none',borderRadius:8,padding:'8px 14px',cursor:'pointer',fontWeight:500},
  card:{background:'#fff',borderRadius:12,padding:16,border:'1px solid #e3e8f0',boxShadow:'0 1px 3px rgba(0,0,0,0.04)'},
  panel:{background:'#fff',borderRadius:12,padding:16,border:'1px solid #e3e8f0',boxShadow:'0 1px 3px rgba(0,0,0,0.04)',marginBottom:16},
  muted:'#64748b', th:{textAlign:'left' as const,padding:'8px 4px',borderBottom:'1px solid #e3e8f0',color:'#64748b',fontWeight:500},
  td:{padding:'8px 4px',borderBottom:'1px solid #f1f5f9'}, btnPrimary:{background:'#16a34a',color:'#fff',border:'none',borderRadius:8,padding:'10px 16px',fontWeight:600,cursor:'pointer',marginRight:8},
  btnDanger:{background:'#dc2626',color:'#fff',border:'none',borderRadius:8,padding:'10px 16px',fontWeight:600,cursor:'pointer'}
};
const darkTheme:any = {
  root:{fontFamily:'Inter,system-ui,sans-serif',background:'#0b1220',color:'#e6edf3',minHeight:'100vh',padding:24},
  toggle:{background:'#e6edf3',color:'#0b1220',border:'none',borderRadius:8,padding:'8px 14px',cursor:'pointer',fontWeight:500},
  card:{background:'#121a2b',borderRadius:12,padding:16,border:'1px solid #1f2a40'},
  panel:{background:'#121a2b',borderRadius:12,padding:16,border:'1px solid #1f2a40',marginBottom:16},
  muted:'#8892a0', th:{textAlign:'left' as const,padding:'8px 4px',borderBottom:'1px solid #1f2a40',color:'#8892a0',fontWeight:500},
  td:{padding:'8px 4px',borderBottom:'1px solid #141c2e'}, btnPrimary:{background:'#3ddc84',color:'#0b1220',border:'none',borderRadius:8,padding:'10px 16px',fontWeight:600,cursor:'pointer',marginRight:8},
  btnDanger:{background:'#ff5c5c',color:'#0b1220',border:'none',borderRadius:8,padding:'10px 16px',fontWeight:600,cursor:'pointer'}
};

function Card({t,title,value}:{t:any;title:string;value:any}) {
  return <div style={t.card}><div style={{fontSize:12,opacity:0.6,marginBottom:6}}>{title}</div><div style={{fontSize:24,fontWeight:600}}>{value}</div></div>;
}
function Panel({t,title,children}:{t:any;title:string;children:any}) {
  return <div style={t.panel}><div style={{fontSize:14,fontWeight:600,marginBottom:12}}>{title}</div>{children}</div>;
}
function Stat({t,label,value}:{t:any;label:string;value:any}) {
  return <div><div style={{fontSize:11,opacity:0.6}}>{label}</div><div style={{fontSize:18,fontWeight:600}}>{value}</div></div>;
}
