import React, { useEffect, useState } from 'react';

export default function App() {
  const [state, setState] = useState<any>(null);
  useEffect(() => { fetch('/api/v1/events/E-001/state').then(r=>r.json()).then(setState).catch(()=>setState({status:'mock'})); }, []);
  return (
    <div style={{fontFamily:'sans-serif',padding:24}}>
      <h1>BrownIn DISCOM Dashboard</h1>
      <p>Forecast deficit, proposal, approve/abort, live relief, receipts.</p>
      <pre>{JSON.stringify(state,null,2)}</pre>
    </div>
  );
}
