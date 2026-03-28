import { useState, useEffect, useRef, useMemo } from "react";

const API = "/api";
const pdfUrl = (p) => p ? `${API}/pdf?path=${encodeURIComponent(p)}` : null;

// ─── Theme: Bentley dark with gold instrumentation ───────────────────
const T = {
  bg:"#08080a", surface:"#0f0f13", surfaceHover:"#151519", surfaceActive:"#1a1a20",
  border:"#1a1a22", borderLight:"#252530", borderFocus:"#3a3a48",
  gold:"#c9a84c", goldDim:"#8a7a3a", goldBright:"#e0c060",
  goldGlow:"rgba(201,168,76,0.08)", goldGlowStrong:"rgba(201,168,76,0.18)",
  text:"#e8e4dd", textDim:"#9a9690", textMuted:"#5a5660",
  accent:"#5a7fb5", success:"#4a9a6a", danger:"#b54a4a", warn:"#b5854a",
  mono:"'JetBrains Mono','Fira Code',monospace",
  serif:"'Playfair Display',Georgia,serif",
  sans:"'Inter','Helvetica Neue',sans-serif",
};

const CSS = `
  @import url('https://fonts.googleapis.com/css2?family=Playfair+Display:wght@300;400;600&family=JetBrains+Mono:wght@300;400;500&family=Inter:wght@300;400;500;600&display=swap');
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
  body { background:${T.bg}; color:${T.text}; font-family:${T.sans}; -webkit-font-smoothing:antialiased; }
  ::selection { background:${T.goldGlowStrong}; color:${T.text}; }
  ::-webkit-scrollbar { width:6px; } ::-webkit-scrollbar-track { background:transparent; }
  ::-webkit-scrollbar-thumb { background:${T.border}; border-radius:3px; }
  ::-webkit-scrollbar-thumb:hover { background:${T.borderLight}; }
  @keyframes fadeIn { from{opacity:0;transform:translateY(4px)} to{opacity:1;transform:translateY(0)} }
  @keyframes slideIn { from{opacity:0;transform:translateX(-8px)} to{opacity:1;transform:translateX(0)} }
  @keyframes blink { 50%{opacity:0} }
  @keyframes shimmer { 0%{background-position:-200% 0} 100%{background-position:200% 0} }
  @keyframes breathe { 0%,100%{opacity:0.4} 50%{opacity:0.8} }
  input:focus,textarea:focus,select:focus { outline:none; }
  a { color:${T.goldDim}; text-decoration:none; transition:color 0.2s; }
  a:hover { color:${T.gold}; }
`;

// ─── Helpers ─────────────────────────────────────────────────────────
const isCloud = (m) => m && m.startsWith("claude-");
const modelLabel = (m) => {
  if (!m) return "Default";
  if (m.includes("opus")) return "Opus 4.6";
  if (m.includes("sonnet")) return "Sonnet 4.6";
  return m.split(":")[0];
};
const costEstimate = (model, inTok, outTok) => {
  if (!isCloud(model)) return null;
  const rates = model.includes("opus") ? [0.015, 0.075] : [0.003, 0.015];
  return ((inTok * rates[0] + outTok * rates[1]) / 1000).toFixed(3);
};

function SimBar({ value }) {
  const pct = Math.round(value * 100);
  const c = pct >= 75 ? T.gold : pct >= 60 ? T.goldDim : T.textMuted;
  return (
    <div style={{display:"flex",alignItems:"center",gap:6,flexShrink:0}}>
      <div style={{width:48,height:3,borderRadius:2,background:T.border,overflow:"hidden"}}>
        <div style={{width:`${pct}%`,height:"100%",borderRadius:2,background:c,transition:"width 0.5s"}}/>
      </div>
      <span style={{fontFamily:T.mono,fontSize:10,color:c,minWidth:28}}>{pct}%</span>
    </div>
  );
}

function Tag({ children, color = T.goldDim }) {
  return <span style={{fontFamily:T.mono,fontSize:9,color,background:`${color}15`,padding:"2px 7px",borderRadius:3,letterSpacing:0.3}}>{children}</span>;
}

// ─── Result Cards ────────────────────────────────────────────────────
function PaperCard({ paper, i }) {
  const isKw = paper.match_type === "keyword";
  return (
    <div style={{background:T.surface,border:`1px solid ${T.border}`,borderRadius:8,padding:"14px 16px",
      borderLeft:`3px solid ${isKw ? T.accent : T.gold}`,
      animation:`fadeIn 0.3s ease ${i*0.05}s both`,transition:"border-color 0.2s"}}
      onMouseEnter={e=>e.currentTarget.style.borderColor=T.borderLight}
      onMouseLeave={e=>e.currentTarget.style.borderColor=T.border}>
      <div style={{display:"flex",justifyContent:"space-between",alignItems:"flex-start",gap:10}}>
        <div style={{flex:1,minWidth:0}}>
          {paper.pdf_path ? (
            <a href={pdfUrl(paper.pdf_path)} target="_blank" rel="noopener"
              style={{fontFamily:T.serif,fontSize:14,color:T.text,fontWeight:500,lineHeight:1.4,display:"block",marginBottom:6}}>
              {paper.title}
            </a>
          ) : (
            <div style={{fontFamily:T.serif,fontSize:14,color:T.text,fontWeight:500,lineHeight:1.4,marginBottom:6}}>{paper.title}</div>
          )}
          <div style={{display:"flex",gap:8,flexWrap:"wrap",alignItems:"center"}}>
            {paper.authors && <span style={{fontFamily:T.sans,fontSize:11,color:T.textDim}}>{paper.authors}</span>}
            {paper.year && <Tag>{paper.year}</Tag>}
            {isKw && <Tag color={T.accent}>keyword</Tag>}
          </div>
        </div>
        <SimBar value={paper.similarity}/>
      </div>
    </div>
  );
}

function ChunkCard({ chunk, i }) {
  const [open, setOpen] = useState(false);
  return (
    <div style={{background:T.surface,border:`1px solid ${T.border}`,borderRadius:8,padding:"14px 16px",
      borderLeft:`3px solid ${T.accent}`,animation:`fadeIn 0.3s ease ${i*0.05}s both`,cursor:"pointer"}}
      onClick={()=>setOpen(!open)}>
      <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",gap:10}}>
        <div style={{flex:1,minWidth:0}}>
          <span style={{fontFamily:T.serif,fontSize:13,color:T.text,fontWeight:500}}>{chunk.title}</span>
          <span style={{fontFamily:T.mono,fontSize:9,color:T.textMuted,marginLeft:8}}>
            {chunk.chunk_index}/{chunk.total_chunks}
          </span>
        </div>
        <SimBar value={chunk.similarity}/>
      </div>
      {open && (
        <div style={{marginTop:10,fontFamily:T.mono,fontSize:11,color:T.textDim,lineHeight:1.7,
          background:T.bg,borderRadius:6,padding:"10px 12px",maxHeight:200,overflow:"auto",
          whiteSpace:"pre-wrap",border:`1px solid ${T.border}`}}>
          {chunk.text}
        </div>
      )}
    </div>
  );
}

// ─── Search View ─────────────────────────────────────────────────────
function SearchView() {
  const [q, setQ] = useState("");
  const [mode, setMode] = useState("both");
  const [n, setN] = useState(10);
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [cold, setCold] = useState(false);
  const inputRef = useRef(null);

  useEffect(() => { inputRef.current?.focus(); }, []);

  const doSearch = async () => {
    if (!q.trim()) return;
    setLoading(true); setCold(false);
    const timer = setTimeout(() => setCold(true), 3000);
    try {
      const r = await fetch(`${API}/search`, {
        method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({ query:q.trim(), n, mode })
      });
      setResults(await r.json());
    } catch(e) { setResults({ error: e.message }); }
    clearTimeout(timer); setLoading(false);
  };

  const total = (results?.papers?.length||0) + (results?.chunks?.length||0);

  return (
    <div>
      {/* Search bar */}
      <div style={{display:"flex",gap:8,alignItems:"stretch",background:T.surface,
        border:`1px solid ${T.border}`,borderRadius:10,padding:5,marginBottom:20,
        transition:"border-color 0.3s"}}
        onFocus={e=>e.currentTarget.style.borderColor=T.goldDim}
        onBlur={e=>e.currentTarget.style.borderColor=T.border}>
        <input ref={inputRef} value={q} onChange={e=>setQ(e.target.value)}
          onKeyDown={e=>e.key==="Enter"&&doSearch()}
          placeholder="Search papers, chunks, or ask anything..."
          style={{flex:1,background:"transparent",border:"none",fontFamily:T.sans,fontSize:14,
            color:T.text,padding:"10px 12px"}}/>
        <select value={mode} onChange={e=>setMode(e.target.value)}
          style={{background:T.bg,border:`1px solid ${T.border}`,borderRadius:6,
            fontFamily:T.mono,fontSize:10,color:T.textDim,padding:"0 10px",cursor:"pointer"}}>
          <option value="both">All</option>
          <option value="papers">Papers</option>
          <option value="chunks">Chunks</option>
        </select>
        <select value={n} onChange={e=>setN(+e.target.value)}
          style={{background:T.bg,border:`1px solid ${T.border}`,borderRadius:6,
            fontFamily:T.mono,fontSize:10,color:T.textDim,padding:"0 8px",cursor:"pointer",width:44}}>
          {[5,10,20].map(v=><option key={v} value={v}>{v}</option>)}
        </select>
        <button onClick={doSearch} disabled={loading}
          style={{background:loading?T.goldDim:T.gold,border:"none",borderRadius:6,padding:"0 20px",
            fontFamily:T.mono,fontSize:11,fontWeight:600,color:T.bg,cursor:loading?"wait":"pointer",
            letterSpacing:1,transition:"all 0.2s"}}>
          {loading?"···":"SEARCH"}
        </button>
      </div>

      {/* Loading */}
      {loading && (
        <div style={{textAlign:"center",padding:"40px 0"}}>
          <div style={{fontFamily:T.mono,fontSize:11,color:T.goldDim,marginBottom:8}}>
            {cold ? "Warming vector engine (first query takes ~20s)..." : "Searching corpus..."}
          </div>
          <div style={{width:120,height:2,borderRadius:1,background:T.border,margin:"0 auto",overflow:"hidden"}}>
            <div style={{height:"100%",background:`linear-gradient(90deg,transparent,${T.gold},transparent)`,
              backgroundSize:"200% 100%",animation:"shimmer 1.5s linear infinite"}}/>
          </div>
        </div>
      )}

      {/* Results */}
      {results && !results.error && !loading && (
        <div>
          <div style={{fontFamily:T.mono,fontSize:10,color:T.textMuted,marginBottom:14,display:"flex",gap:12}}>
            <span style={{color:T.textDim}}>"{results.query}"</span>
            <span>{results.papers?.length||0} papers</span>
            <span>{results.chunks?.length||0} chunks</span>
            <span>{results.elapsed}s</span>
          </div>

          {total === 0 && (
            <div style={{textAlign:"center",padding:"40px 0",color:T.textMuted,fontFamily:T.sans,fontSize:13}}>
              No matches found. Try longer queries — semantic search works better with phrases than single words.
            </div>
          )}

          {results.papers?.length > 0 && (
            <div style={{marginBottom:20}}>
              <div style={{fontFamily:T.mono,fontSize:9,color:T.goldDim,textTransform:"uppercase",
                letterSpacing:2,marginBottom:10}}>Papers</div>
              <div style={{display:"flex",flexDirection:"column",gap:8}}>
                {results.papers.map((p,i)=><PaperCard key={p.id||i} paper={p} i={i}/>)}
              </div>
            </div>
          )}

          {results.chunks?.length > 0 && (
            <div>
              <div style={{fontFamily:T.mono,fontSize:9,color:T.accent,textTransform:"uppercase",
                letterSpacing:2,marginBottom:10}}>Chunks</div>
              <div style={{display:"flex",flexDirection:"column",gap:8}}>
                {results.chunks.map((c,i)=><ChunkCard key={c.id||i} chunk={c} i={i}/>)}
              </div>
            </div>
          )}
        </div>
      )}

      {results?.error && (
        <div style={{background:T.surface,border:`1px solid ${T.danger}`,borderRadius:8,
          padding:"14px 16px",fontFamily:T.mono,fontSize:12,color:T.danger}}>
          Connection failed: {results.error}
        </div>
      )}
    </div>
  );
}

// ─── Chat Components ─────────────────────────────────────────────────
function useTypewriter(text, speed = 10) {
  const [displayed, setDisplayed] = useState("");
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (!text) { setDisplayed(""); setDone(true); return; }
    setDisplayed(""); setDone(false);
    let i = 0;
    const id = setInterval(() => { i++; setDisplayed(text.slice(0,i)); if(i>=text.length){clearInterval(id);setDone(true);} }, speed);
    return () => clearInterval(id);
  }, [text, speed]);
  return { displayed, done };
}

function ThinkingIndicator() {
  return (
    <div style={{display:"flex",justifyContent:"flex-start",marginBottom:14,animation:"fadeIn 0.3s ease"}}>
      <div style={{background:T.surface,border:`1px solid ${T.border}`,borderRadius:"12px 12px 12px 2px",padding:"12px 16px",minWidth:180}}>
        <div style={{fontFamily:T.mono,fontSize:9,color:T.goldDim,textTransform:"uppercase",letterSpacing:2,marginBottom:8}}>JARVIS</div>
        <div style={{display:"flex",alignItems:"center",gap:8}}>
          <div style={{fontFamily:T.mono,fontSize:11,color:T.textDim}}>Searching corpus & reasoning</div>
          <span style={{animation:"breathe 1.5s ease infinite",color:T.gold}}>●</span>
        </div>
        <div style={{marginTop:8,height:2,borderRadius:1,background:T.border,overflow:"hidden"}}>
          <div style={{height:"100%",background:`linear-gradient(90deg,transparent,${T.gold},transparent)`,
            backgroundSize:"200% 100%",animation:"shimmer 1.5s linear infinite"}}/>
        </div>
      </div>
    </div>
  );
}

function ChatMessage({ msg, isLast }) {
  const { displayed, done } = useTypewriter(isLast && msg.role==="jarvis" ? msg.text : null, 8);
  const text = isLast && msg.role==="jarvis" ? displayed : msg.text;
  const isUser = msg.role === "user";
  const [thinkOpen, setThinkOpen] = useState(false);

  return (
    <div style={{display:"flex",justifyContent:isUser?"flex-end":"flex-start",marginBottom:14,animation:"fadeIn 0.3s ease"}}>
      <div style={{maxWidth:"80%",background:isUser?T.goldGlow:T.surface,
        border:`1px solid ${isUser?T.goldDim+"40":T.border}`,
        borderRadius:isUser?"12px 12px 2px 12px":"12px 12px 12px 2px",padding:"12px 16px"}}>

        {!isUser && (
          <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",marginBottom:6}}>
            <span style={{fontFamily:T.mono,fontSize:9,color:T.goldDim,textTransform:"uppercase",letterSpacing:2}}>JARVIS</span>
            <div style={{display:"flex",gap:8,alignItems:"center"}}>
              {msg.model && <span style={{fontFamily:T.mono,fontSize:9,color:T.textMuted}}>{modelLabel(msg.model)}</span>}
              {msg.cost && <span style={{fontFamily:T.mono,fontSize:9,color:T.warn}}>~${msg.cost}</span>}
            </div>
          </div>
        )}

        {/* Collapsible thinking */}
        {!isUser && msg.thinking && (
          <button onClick={()=>setThinkOpen(!thinkOpen)}
            style={{width:"100%",background:T.bg,border:`1px solid ${T.border}`,borderRadius:4,
              padding:"4px 8px",cursor:"pointer",fontFamily:T.mono,fontSize:9,color:T.textMuted,
              marginBottom:8,textAlign:"left",transition:"border-color 0.2s"}}
            onMouseEnter={e=>e.currentTarget.style.borderColor=T.borderLight}
            onMouseLeave={e=>e.currentTarget.style.borderColor=T.border}>
            {thinkOpen?"▾":"▸"} Reasoning ({(msg.thinking.length/1000).toFixed(1)}k)
          </button>
        )}
        {thinkOpen && msg.thinking && (
          <div style={{marginBottom:8,padding:"8px 10px",background:T.bg,borderRadius:4,
            border:`1px solid ${T.border}`,maxHeight:250,overflowY:"auto",
            fontFamily:T.mono,fontSize:10,color:T.textMuted,lineHeight:1.6,whiteSpace:"pre-wrap"}}>{msg.thinking}</div>
        )}

        {/* Answer */}
        <div style={{fontFamily:T.sans,fontSize:13,color:T.text,lineHeight:1.7,whiteSpace:"pre-wrap"}}>
          {text}
          {isLast && msg.role==="jarvis" && !done && (
            <span style={{display:"inline-block",width:2,height:14,background:T.gold,marginLeft:1,animation:"blink 0.8s step-end infinite",verticalAlign:"text-bottom"}}/>
          )}
        </div>

        {/* Sources */}
        {msg.sources?.length > 0 && (done || !isLast) && (
          <div style={{marginTop:10,paddingTop:8,borderTop:`1px solid ${T.border}`}}>
            <div style={{fontFamily:T.mono,fontSize:8,color:T.textMuted,textTransform:"uppercase",letterSpacing:1.5,marginBottom:4}}>Sources</div>
            {msg.sources.map((s,i) => (
              <div key={i} style={{fontFamily:T.sans,fontSize:10,color:T.textDim,padding:"1px 0",display:"flex",gap:4}}>
                <span style={{color:T.goldDim,flexShrink:0}}>[{(s.similarity*100).toFixed(0)}%]</span>
                {s.pdf_path ? (
                  <a href={pdfUrl(s.pdf_path)} target="_blank" rel="noopener">{s.title} {s.year?`(${s.year})`:""}</a>
                ) : (
                  <span>{s.title} {s.year?`(${s.year})`:""}</span>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

// ─── Chat View ───────────────────────────────────────────────────────
const SUGGESTIONS = [
  "What FBAR fabrication methods exist?",
  "Explain QCM mass sensitivity",
  "Compare ZnO vs AlN thin films",
  "How do neural networks learn?",
  "What is retrieval augmented generation?",
  "Explain the transformer attention mechanism",
  "How does piezoelectric coupling work in BAW devices?",
  "What biosensor surface functionalisation methods exist?",
];

function ChatView() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [model, setModel] = useState("claude-sonnet-4-6");
  const [models, setModels] = useState({ models:[], cloud_configured:false });
  const endRef = useRef(null);
  const inputRef = useRef(null);

  const suggestions = useMemo(() => {
    const shuffled = [...SUGGESTIONS].sort(() => Math.random() - 0.5);
    return shuffled.slice(0, 3);
  }, []);

  useEffect(() => { endRef.current?.scrollIntoView({behavior:"smooth"}); }, [messages]);
  useEffect(() => { (async()=>{try{const r=await fetch(`${API}/models`);setModels(await r.json());}catch{}})(); }, []);
  useEffect(() => { inputRef.current?.focus(); }, []);

  const send = async () => {
    if (!input.trim() || loading) return;
    const q = input.trim(); setInput("");
    setMessages(prev => [...prev, {role:"user", text:q}]);
    setLoading(true);
    try {
      const r = await fetch(`${API}/chat`, {
        method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({ question:q, model, n_chunks:5, n_papers:3 })
      });
      const d = await r.json();
      const sources = [...(d.sources_papers||[]), ...(d.sources_chunks||[])];
      const cost = d.usage ? costEstimate(model, d.usage.input_tokens, d.usage.output_tokens) : null;
      setMessages(prev => [...prev, {role:"jarvis", text:d.answer, thinking:d.thinking||"", sources, model:d.model, cost}]);
    } catch(e) {
      setMessages(prev => [...prev, {role:"jarvis", text:`Connection error: ${e.message}`}]);
    }
    setLoading(false);
  };

  return (
    <div style={{display:"flex",flexDirection:"column",height:"calc(100vh - 140px)",minHeight:400}}>
      {/* Model selector bar — compact, always visible */}
      <div style={{display:"flex",gap:10,alignItems:"center",padding:"8px 0 12px 0",borderBottom:`1px solid ${T.border}`,marginBottom:12}}>
        <span style={{fontFamily:T.mono,fontSize:9,color:T.textMuted,textTransform:"uppercase",letterSpacing:1.5}}>Brain</span>
        <select value={model} onChange={e=>setModel(e.target.value)}
          style={{flex:1,maxWidth:320,background:T.surface,border:`1px solid ${T.border}`,borderRadius:6,
            padding:"6px 10px",fontFamily:T.mono,fontSize:11,color:T.text,cursor:"pointer"}}>
          <optgroup label="Cloud (Anthropic)">
            {models.models?.filter(m=>m.tier&&m.tier!=='local').map(m=>(
              <option key={m.name} value={m.name} disabled={!m.available}>
                {m.label || m.name}{!m.available?" (no API key)":""}
              </option>
            ))}
          </optgroup>
          <optgroup label="Local (Ollama)">
            {models.models?.filter(m=>!m.tier||m.tier==='local').map(m=>(
              <option key={m.name} value={m.name}>{m.name} ({m.size_mb}MB)</option>
            ))}
          </optgroup>
        </select>
        {isCloud(model) && (
          <span style={{fontFamily:T.mono,fontSize:9,color:T.warn}}>
            ~{model.includes("opus")?"8":"2"}p/query
          </span>
        )}
        {!isCloud(model) && (
          <span style={{fontFamily:T.mono,fontSize:9,color:T.success}}>free · local</span>
        )}
      </div>

      {/* Messages area */}
      <div style={{flex:1,overflowY:"auto",padding:"12px 0",scrollbarWidth:"thin",scrollbarColor:`${T.border} transparent`}}>
        {messages.length === 0 && (
          <div style={{textAlign:"center",padding:"60px 20px"}}>
            <div style={{fontFamily:T.serif,fontSize:24,color:T.gold,fontWeight:300,marginBottom:8,letterSpacing:1}}>Ask Jarvis</div>
            <div style={{fontFamily:T.sans,fontSize:12,color:T.textMuted,maxWidth:380,margin:"0 auto",lineHeight:1.6,marginBottom:28}}>
              Grounded in {">"}6,500 scientific papers and textbooks. Answers are synthesised with source citations.
            </div>
            <div style={{display:"flex",gap:8,justifyContent:"center",flexWrap:"wrap"}}>
              {suggestions.map(s => (
                <button key={s} onClick={()=>setInput(s)}
                  style={{background:T.surface,border:`1px solid ${T.border}`,borderRadius:16,padding:"6px 14px",
                    fontFamily:T.sans,fontSize:11,color:T.textDim,cursor:"pointer",transition:"all 0.2s"}}
                  onMouseEnter={e=>{e.currentTarget.style.borderColor=T.goldDim;e.currentTarget.style.color=T.text}}
                  onMouseLeave={e=>{e.currentTarget.style.borderColor=T.border;e.currentTarget.style.color=T.textDim}}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m,i) => <ChatMessage key={i} msg={m} isLast={i===messages.length-1}/>)}
        {loading && <ThinkingIndicator/>}
        <div ref={endRef}/>
      </div>

      {/* Input bar */}
      <div style={{display:"flex",gap:8,paddingTop:12,borderTop:`1px solid ${T.border}`}}>
        <input ref={inputRef} value={input} onChange={e=>setInput(e.target.value)}
          onKeyDown={e=>e.key==="Enter"&&!e.shiftKey&&send()}
          placeholder="Ask a question..." disabled={loading}
          style={{flex:1,background:T.surface,border:`1px solid ${T.border}`,borderRadius:10,
            padding:"12px 14px",fontFamily:T.sans,fontSize:13,color:T.text,transition:"border-color 0.3s"}}
          onFocus={e=>e.target.style.borderColor=T.goldDim}
          onBlur={e=>e.target.style.borderColor=T.border}/>
        <button onClick={send} disabled={loading||!input.trim()}
          style={{background:input.trim()?T.gold:T.border,border:"none",borderRadius:10,padding:"0 22px",
            fontFamily:T.mono,fontSize:11,fontWeight:600,color:input.trim()?T.bg:T.textMuted,
            cursor:input.trim()?"pointer":"default",letterSpacing:1,transition:"all 0.2s"}}>
          SEND
        </button>
      </div>
    </div>
  );
}

// ─── Neural Canvas (compact header animation) ───────────────────────
function NeuralCanvas() {
  const canvasRef = useRef(null);
  const animRef = useRef(null);
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const W = canvas.width = canvas.offsetWidth * 2;
    const H = canvas.height = canvas.offsetHeight * 2;
    ctx.scale(2, 2);
    const w = W/2, h = H/2;
    const layers = [3,5,7,5,3];
    const nodes = [];
    const edges = [];
    layers.forEach((count, li) => {
      const x = 40 + (li/(layers.length-1)) * (w-80);
      for (let ni=0; ni<count; ni++) {
        const y = (h/2) + (ni-(count-1)/2) * 14;
        nodes.push({x,y,layer:li,r:2+Math.random()*1.5,phase:Math.random()*Math.PI*2});
      }
    });
    for (let li=0; li<layers.length-1; li++) {
      const curr = nodes.filter(n=>n.layer===li);
      const next = nodes.filter(n=>n.layer===li+1);
      curr.forEach(a => next.forEach(b => { if (Math.random()>0.3) edges.push({a,b,str:0.15+Math.random()*0.35}); }));
    }
    const particles = [];
    for (let i=0;i<10;i++) { const e=edges[Math.floor(Math.random()*edges.length)]; particles.push({edge:e,t:Math.random(),speed:0.003+Math.random()*0.005}); }
    const G=[201,168,76];
    function draw(time) {
      ctx.clearRect(0,0,w,h);
      edges.forEach(e=>{ctx.beginPath();ctx.moveTo(e.a.x,e.a.y);ctx.lineTo(e.b.x,e.b.y);ctx.strokeStyle="rgba("+G[0]+","+G[1]+","+G[2]+","+(e.str*0.25)+")";ctx.lineWidth=0.4;ctx.stroke();});
      particles.forEach(p=>{p.t+=p.speed;if(p.t>1){p.t=0;p.edge=edges[Math.floor(Math.random()*edges.length)];}const x=p.edge.a.x+(p.edge.b.x-p.edge.a.x)*p.t;const y=p.edge.a.y+(p.edge.b.y-p.edge.a.y)*p.t;const grd=ctx.createRadialGradient(x,y,0,x,y,3);grd.addColorStop(0,"rgba("+G[0]+","+G[1]+","+G[2]+",0.7)");grd.addColorStop(1,"rgba("+G[0]+","+G[1]+","+G[2]+",0)");ctx.beginPath();ctx.arc(x,y,3,0,Math.PI*2);ctx.fillStyle=grd;ctx.fill();});
      nodes.forEach(n=>{const pulse=Math.sin(time*0.002+n.phase)*0.5+0.5;const r=n.r+pulse;ctx.beginPath();ctx.arc(n.x,n.y,r,0,Math.PI*2);ctx.fillStyle="rgba("+G[0]+","+G[1]+","+G[2]+","+(0.4+pulse*0.4)+")";ctx.fill();});
      animRef.current=requestAnimationFrame(draw);
    }
    animRef.current=requestAnimationFrame(draw);
    return ()=>cancelAnimationFrame(animRef.current);
  },[]);
  return <canvas ref={canvasRef} style={{width:"100%",height:"100%",display:"block",opacity:0.6}}/>;
}

// ─── App Shell ───────────────────────────────────────────────────────
export default function App() {
  const [view, setView] = useState("search");
  const [stats, setStats] = useState(null);
  const [apiAlive, setApiAlive] = useState(null);

  useEffect(() => {
    (async () => {
      try {
        const r = await fetch(`${API}/stats`);
        setStats(await r.json());
        setApiAlive(true);
      } catch { setApiAlive(false); }
    })();
  }, []);

  return (
    <div style={{minHeight:"100vh",background:T.bg,color:T.text,fontFamily:T.sans}}>
      <style>{CSS}</style>
      <div style={{maxWidth:900,margin:"0 auto",padding:"0 20px"}}>

        {/* Header */}
        <header style={{display:"flex",alignItems:"center",justifyContent:"space-between",padding:"20px 0 16px 0"}}>
          <div style={{display:"flex",alignItems:"center",gap:12}}>
            <div style={{width:36,height:36,borderRadius:"50%",
              background:`linear-gradient(135deg,${T.gold} 0%,${T.goldDim} 100%)`,
              display:"flex",alignItems:"center",justifyContent:"center",
              fontFamily:T.serif,fontSize:17,fontWeight:700,color:T.bg}}>J</div>
            <div>
              <div style={{fontFamily:T.serif,fontSize:18,fontWeight:300,color:T.text,letterSpacing:2}}>JARVIS</div>
              <div style={{fontFamily:T.mono,fontSize:8,color:T.textMuted,textTransform:"uppercase",letterSpacing:1.5,marginTop:1}}>Research Intelligence System</div>
            </div>
          </div>
          <div style={{display:"flex",alignItems:"center",gap:6}}>
            {stats && (
              <span style={{fontFamily:T.mono,fontSize:9,color:T.textMuted}}>
                {stats.manifest_docs?.toLocaleString()} docs
              </span>
            )}
            <div style={{width:6,height:6,borderRadius:"50%",
              background:apiAlive===null?T.textMuted:apiAlive?T.success:T.danger,
              boxShadow:apiAlive?`0 0 6px ${T.success}`:"none",transition:"all 0.5s"}}/>
          </div>
        </header>

        {/* Neural fabric banner — compact */}
        <div style={{position:"relative",height:64,margin:"0 0 0 0",overflow:"hidden",borderRadius:8,background:T.surface,border:`1px solid ${T.border}`}}>
          <NeuralCanvas/>
        </div>

        {/* Navigation — clean tabs, not search bars */}
        <nav style={{display:"flex",gap:2,padding:"0 0 16px 0",borderBottom:`1px solid ${T.border}`}}>
          {[{id:"search",label:"Search"},{id:"chat",label:"Chat"}].map(tab=>(
            <button key={tab.id} onClick={()=>setView(tab.id)}
              style={{background:view===tab.id?T.surfaceActive:"transparent",
                border:`1px solid ${view===tab.id?T.borderLight:"transparent"}`,
                borderRadius:6,padding:"6px 16px",fontFamily:T.mono,fontSize:11,
                color:view===tab.id?T.gold:T.textDim,cursor:"pointer",transition:"all 0.2s",
                letterSpacing:0.5}}
              onMouseEnter={e=>{if(view!==tab.id)e.currentTarget.style.color=T.text}}
              onMouseLeave={e=>{if(view!==tab.id)e.currentTarget.style.color=T.textDim}}>
              {tab.label}
            </button>
          ))}
        </nav>

        {/* Content */}
        <main style={{padding:"16px 0 40px 0"}}>
          {view==="search" && <SearchView/>}
          {view==="chat" && <ChatView/>}
        </main>

        <footer style={{padding:"16px 0 24px 0",borderTop:`1px solid ${T.border}`,textAlign:"center"}}>
          <div style={{fontFamily:T.mono,fontSize:9,color:T.textMuted,letterSpacing:0.5}}>
            Ontos Labs Ltd · JARVIS v2
          </div>
        </footer>
      </div>
    </div>
  );
}
