import React, { useEffect, useState, useRef, useId } from "react";
import { createRoot } from "react-dom/client";
import {
  Archive, Bell, BookOpen, Pencil, Trash2, Activity, GitCompare, Settings, Cpu, Monitor, Network,
  LayoutDashboard,
  Wallet,
  BrainCircuit,
  Newspaper,
  ScrollText,
  ShieldCheck,
  RefreshCw,
  Play,
  Pause,
  Square,
  ChevronDown,
  ChevronRight,
  ArrowRight,
  Clock3,
  Layers,
  Check,
  X,
  Menu,
  Radio,
  TrendingUp,
  Scale,
  CandlestickChart,
  ChartSpline,
  Shield,
  Plus,
  CircleAlert,
  ExternalLink,
  Orbit,
  Database,
  CircleCheck,
} from "lucide-react";
import "./theme.css";
import "./edition.css";
import {t, language, themePreference, applyTheme} from "./preferences";
import Guide from "./Guide";
function readRoute(){
  const [name,section,mode,action]=location.hash.slice(1).split("/");
  return {copy:action==="copy",page:Object.hasOwn(nav,name)?name:"accueil",section:section||"general",newMode:mode==="multi"?"multi":"duo"};
}
const fmt = (n, d = 2) =>
  (Math.abs(+n) < 0.5 * 10 ** -d ? 0 : Number(n)).toLocaleString(language==="en"?"en-GB":"fr-FR", {
    minimumFractionDigits: d,
    maximumFractionDigits: d,
  });
const precision = (n) => Math.abs(+n) > 0 && Math.abs(+n) < 10
  ? Math.min(12, 4 - Math.floor(Math.log10(Math.abs(+n)))) : 2;
const symbolFor = currency => currency==="USD"?"$":"€";
const formatMoney = currency => (n,d=precision(n)) => fmt(n,d)+" "+symbolFor(currency);
const money = formatMoney("EUR");
const pct = (n, d = 2) => {
  const magnitude = Math.abs(+n);
  if (magnitude && magnitude < 0.0001)
    return (n < 0 ? "> −" : "< +") + fmt(0.0001, 4) + " %";
  while (magnitude && magnitude < 0.5 * 10 ** -d && d < 4) d++;
  return (+n > 0 ? "+" : "") + fmt(n, d) + " %";
};
const label = (s) => t(
  ({
    __proto__: null,
    modere: t("Modéré"),
    verification: t("Vérification"),
    openai: "OpenAI",
    openrouter: "OpenRouter",
    complet: t("Complet"),
    neutral: t("Neutre"),
    positive: t("Positif"),
    negative: t("Négatif"),
    euros: "Euros",
    conservation: t("Achat-conservation"),
  })[s] || (s ? s[0].toUpperCase() + s.slice(1) : "—"));
const modes = { duo: "BTC + ETH", multi: t("Multicrypto") };
function sessionName(state,key) {
  if (state.names?.[key]) return state.names[key];
  const [name]=key.split("/");
  if (["phase5/croisement","multidevises/croisement"].includes(key)) return language==="en"?"Automatic campaign":"Campagne automatique";
  return state.modes?.[key]==="multi"?name.replace(/^multi_/,""):name;
}
function sessionTitle(state,key) {
  return sessionName(state,key)+" · "+label(key.split("/")[1]);
}
const providerTitle = state => state.relay?.preferred
  ? "Ollama · " + state.relay.model : label(state.provider) + " · " + (state.router?.model || state.model);
const when = (t, opts) =>
  !t
    ? "—"
    : new Date(+t * 1000).toLocaleString(language==="en"?"en-GB":"fr-FR", {
        timeZone: "Europe/Paris",
        ...opts,
      });
const day = (t) => when(t, { day: "2-digit", month: "short" });
const clock = (t) => when(t, { hour: "2-digit", minute: "2-digit" });
const stamp = (t) => (t ? day(t) + " · " + clock(t) : "—");
const rel = (timestamp, now) => {
  const m = Math.floor((now - timestamp) / 60);
  if(language==="en")return m<1?"Just now":m<60?m+" min ago":m<1440?Math.floor(m/60)+" h ago":day(timestamp);
  return m < 1
    ? t("À l’instant")
    : m < 60
      ? t("Il y a ") + m + " min"
      : m < 1440
        ? t("Il y a ") + Math.floor(m / 60) + " h"
        : day(timestamp);
};
const color = (v) => (v < 0 ? "red" : v > 0 ? "green" : "");
const pairs = ["BTC/EUR", "ETH/EUR"];
const palette = ["#83adff", "#ab92ff", "#f2bf6a", "#59cae8", "#41dfb7"];
const icons = [Layers, TrendingUp, Scale, Newspaper, BrainCircuit];
const nav = {
  accueil: [t("Vue d’ensemble"), LayoutDashboard],
  portefeuilles: [t("Portefeuilles"), Wallet],
  comparateur: [t("Comparateur"), GitCompare],
  agents: [t("Agents IA"), BrainCircuit],
  actualites: [t("Actualités"), Newspaper],
  journal: [t("Journal"), ScrollText],
  sessions: ["Sessions", Layers],
  services: [t("État des services"), Activity],
  parametres: [t("Paramètres"), Settings],
  documentation: ["Documentation", BookOpen],
};
const details = [
  t("Règles techniques seules"),
  t("Probabilité de hausse supérieure à 50 %"),
  t("Marge estimée après frais, écart et glissement"),
  t("Aucune alerte négative récente"),
  t("Marge nette et filtre d’actualités"),
];
const source = (i) => {
  if (i.publisher) return i.publisher;
  try {
    if (new URL(i.source).hostname.endsWith("coindesk.com")) return "CoinDesk";
    return new URL(i.source).hostname
      .replace(/^www\.|^blog\./, "")
      .split(".")[0];
  } catch {
    return "RSS";
  }
};
async function api(url, body, token) {
  const upload = body instanceof File;
  const r = await fetch(
    "/api/" + url,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": upload?"application/zip":"application/json", "X-CT-Token": token||"" },
          body: upload?body:JSON.stringify(body),
        }
      : {},
  );
  if (!r.ok) {
    if(r.status===401&&url!=="auth")location.reload();
    const err = await r.json().catch(() => ({}));
    const error = Error(
      typeof err.detail === "string"
        ? t(err.detail)
        : t("Vérifiez les valeurs saisies ou rechargez le tableau de bord."),
    );
    error.status = r.status;
    throw error;
  }
  return r.json();
}
function Badge({ children, tone = "", icon: Icon }) {
  return (
    <span className={"badge " + tone}>
      {Icon && <Icon size={14} />}
      {children}
    </span>
  );
}
function Tile({ icon: Icon, tint }) {
  return (
    <span className="tile" style={{ "--tint": tint }}>
      <Icon size={18} />
    </span>
  );
}
function Head({ title, action, onClick, hint }) {
  return (
    <div className="cardhead">
      <h2>
        {title}
        {hint && <small>{hint}</small>}
      </h2>
      {action && (
        <button className="link" onClick={onClick}>
          {action}
          <ArrowRight size={15} />
        </button>
      )}
    </div>
  );
}
function Tabs({ options, value, onChange }) {
  return (
    <div className="tabs">
      {options.map(([id, text]) => (
        <button
          key={id}
          aria-label={React.isValidElement(text) ? text.props["aria-label"] : undefined}
          onClick={() => onChange(id)}
          aria-pressed={id === value}
        >
          {text}
        </button>
      ))}
    </div>
  );
}
function Select({ value, onChange, list, icon: Icon, label: aria }) {
  return (
    <label className="select">
      {Icon && <Icon size={16} />}
      <select
        value={value}
        aria-label={aria}
        onChange={(e) => onChange(e.target.value)}
      >
        {list.map(([id, t]) => (
          <option key={id} value={id}>
            {t}
          </option>
        ))}
      </select>
      <ChevronDown size={14} />
    </label>
  );
}
function Empty({ children }) {
  return (
    <div className="empty">
      <Database size={22} />
      {children}
    </div>
  );
}
function Coin({ pair }) {
  return pair.startsWith("BTC/") ? (
    <span className="coin btc">₿</span>
  ) : (
    <span className="coin eth">
      <svg viewBox="0 0 18 26" width="13" height="19">
        <path d="M9 0 1 13l8 4 8-4zM1 15l8 11 8-11-8 4z" fill="#fff" />
        <path fill="#4355be" d="M9 0v17l8-4zM9 19v7l8-11z" opacity=".5" />
      </svg>
    </span>
  );
}
const hasBasket = state => state.pairs.length > 2;
function PairTabs({ pair, setPair, state }) {
  if (state.mode==="multi") return (
    <select aria-label={t("Paire Kraken")} value={pair} onChange={(e) => setPair(e.target.value)}>
      {state.pairs.map((p) => <option key={p}>{p}</option>)}
    </select>
  );
  return (
    <div className="pairs">
      {state.pairs.map((p) => (
        <button aria-pressed={p === pair} onClick={() => setPair(p)} key={p}>
          <Coin pair={p} />
          {p}
        </button>
      ))}
    </div>
  );
}
function Basket({ state, market, pair, setPair }) {
  const money=formatMoney(state.currency);
  const symbols = state.pairs;
  return (
    <section className="card basket" aria-label={t("Marchés suivis")}>
      <div className="row">
        <h3>{symbols.length} {language==="en"?"assets in":"cryptos suivies en"} {state.currency}</h3>
        <span className="caption">{t("Variation sur 24 h · clôtures")}</span>
      </div>
      <div className="basket-grid">
        {symbols.map((p) => {
          const rows = market[p] || [];
          const last = rows.at(-1), previous = rows.at(-25);
          const change = previous && last[0] - previous[0] === 86400
            ? (last[4] / previous[4] - 1) * 100 : null;
          return (
            <button key={p} aria-pressed={p === pair} onClick={() => setPair(p)}
              aria-label={p} title={last ? p + " · " + money(last[4]) + " · " + stamp(last[0]) : p}>
              <b>{p.split("/")[0]}</b>
              <span className={color(change)}>{change == null ? "—" : pct(change, 1)}</span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
function AtlasMark() {
  return <svg width="48" height="36" viewBox="0 0 52 38" aria-hidden="true">
    {Array.from({length:8},(_,i)=>{
      const x=22-i*3,y=6+i*4;
      return <path key={i} d={`M${x} ${y} C${x+4} ${y+1} 22 ${y-5} 26 ${y-5} S${48-x} ${y+1} ${52-x} ${y}`}
        fill="none" stroke="var(--mint)" strokeWidth="2" strokeLinecap="round"/>;
    })}
  </svg>;
}

function marketQuote(state, pair, history) {
  const q = state.quotes[pair];
  const live = state.active && q && state.now - q.timestamp <= +state.settings.max_age_seconds;
  const last = history.at(-1);
  const value = live ? (+q.bid + +q.ask) / 2 : last?.[4];
  // Kraken timestamps mark hourly closes. Never label a gap as a 24-hour return.
  const time = live ? q.timestamp : last?.[0];
  const prior = history.findLast(row => row[0] <= time - 86400);
  const change = prior && time - prior[0] < 90000 && prior[4] > 0
    ? (value / prior[4] - 1) * 100 : null;
  return {value, time, change, live};
}

const assetName = pair => ({BTC:"Bitcoin", ETH:"Ethereum"})[pair.split("/")[0]];
function Quotes({state,market,pair,setPair}) {
  return <div className="pairs quotes">
    {state.pairs.map(symbol=>{
      const {value,time,change,live}=marketQuote(state,symbol,market[symbol] || []);
      return <button key={symbol} aria-pressed={symbol===pair} onClick={()=>setPair(symbol)}>
        <span className="quoteName">{assetName(symbol) && <><Coin pair={symbol}/>{assetName(symbol)}</>} <small>{symbol}</small></span>
        <strong>{value == null ? "—" : formatMoney(state.currency)(value)}</strong>
        <span className="movement">{change == null ? "—" : <b className={color(change)}>{change>0?"↗ ":change<0?"↘ ":""}{pct(change)}</b>} 24 h</span>
        <small>{live ? t("Kraken · Prix médian en direct") : time ? t("Kraken · Clôture du ")+stamp(time) : "Kraken"}</small>
      </button>;
    })}
  </div>;
}

// Project the price profile towards the baseline, smoothing deeper contours.
const Contours = React.memo(function Contours({values,end,base,top,low,high}) {
  const points=values.map((v,i)=>[6+(end-12)*i/(values.length-1),top+(high-v)*(base-top)/(high-low)]);
  let profile=points.map(p=>p[1]);
  return <g fill="none" stroke="var(--mint)" strokeWidth=".75" aria-hidden="true">
    {Array.from({length:32},(_,i)=>{
      const depth=(i+1)/33;
      profile=profile.map((y,j)=> (2*y+(profile[j-1]??y)+(profile[j+1]??y))/4);
      const path=points.map(([x,y],j)=>{
        const level=y+(profile[j]-y)*depth;
        const height=Math.max(y+2,level+(base-level)*depth);
        return (j?"L":"M")+x.toFixed(1)+" "+Math.min(base,height).toFixed(1);
      }).join("");
      return <path key={i} d={path} opacity={.35-.28*depth}/>;
    })}
  </g>;
});

function Plot({
  currency="EUR",
  series,
  times,
  bars,
  candles = false,
  ticks = 5,
  percent = false,
}) {
  const wrap = useRef(null),
    [size, setSize] = useState([640, 230]),
    [hover, setHover] = useState(null);

  useEffect(() => {
    if (!wrap.current) return;
    const obs = new ResizeObserver(([e]) =>
      setSize([e.contentRect.width, e.contentRect.height]),
    );
    obs.observe(wrap.current);
    return () => obs.disconnect();
  }, [times.length > 1]);
  const [w, h] = size,
    n = times.length,
    lastValue = series[0]?.values.at(-1),
    marker = bars ? fmt(lastValue, precision(lastValue)) : "",
    end = w - Math.max(w < 460 ? 62 : 78, marker.length * 7 + 16),
    top = 13,
    base = h - 29;
  if (n < 2) return <Empty>{t("La courbe apparaîtra après deux relevés.")}</Empty>;
  const values = candles
    ? bars.flatMap((row) => [row[2], row[3]])
    : series.flatMap((s) => s.values);
  const max = Math.max(...values),
    min = Math.min(...values),
    span = max - min || Math.abs(max * 0.001) || 1;
  const low = min - span * 0.07,
    high = max + span * 0.07,
    X = (i) => 6 + ((end - 12) * i) / (n - 1),
    Y = (v) => top + ((high - v) * (base - top)) / (high - low);
  const main = series[0],
    digits = Math.min(12, Math.max(percent ? 1 : 0, Math.ceil(Math.log10((ticks - 1) / (high - low))))),
    axis = (v) => fmt(v, digits) + (percent ? " %" : "");
  const idx =
    hover === null
      ? null
      : Math.min(
          n - 1,
          Math.max(0, Math.round(((hover - 6) * (n - 1)) / (end - 12))),
        );
  const volume = bars ? Math.max(...bars.map((b) => b[5]), 1) : 0,
    numX = Math.min(n, Math.max(2, Math.floor(end / 63)), 7);
  const last = Y(main.values.at(-1)),
    unit = (end - 12) / n;
  const line = (s) =>
    s.values
      .map((v, i) => (i ? "L" : "M") + X(i).toFixed(2) + " " + Y(v).toFixed(2))
      .join("");
  return (
    <div
      ref={wrap}
      className="plot"
      tabIndex={0}
      role="group"
      aria-label={enUI ? "Explore values with the left and right arrows" : "Parcourir les valeurs avec les flèches gauche et droite"}
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setHover(null); }}
      onKeyDown={(e) => {
        if (e.key === "Escape") return setHover(null);
        if (e.target !== e.currentTarget) return;
        const index = idx ?? n - 1;
        const next = new Map([["Home", 0], ["End", n - 1], ["ArrowLeft", index - 1], ["ArrowRight", index + 1]]);
        if (!next.has(e.key)) return;
        e.preventDefault();
        setHover(X(Math.min(n - 1, Math.max(0, next.get(e.key)))));
      }}
      onPointerDown={(e) => setHover(e.clientX - e.currentTarget.getBoundingClientRect().left)}
      onPointerLeave={(e) => { if (e.pointerType === "mouse" && !e.currentTarget.matches(":focus-within")) setHover(null); }}
      onPointerMove={(e) =>
        setHover(e.clientX - e.currentTarget.getBoundingClientRect().left)
      }
    >
      <svg
        width="100%"
        height="100%"
        role="img"
        aria-label={t("Évolution · ") + series.map((s) => s.name).join(", ")}
      >
        {Array.from({ length: ticks }, (_, i) => {
          const v = high - ((high - low) * i) / (ticks - 1),
            y = Y(v);
          return (
            <g key={i}>
              <line
                x1="0"
                x2={end}
                y1={y}
                y2={y}
                stroke="var(--edge)"
                strokeDasharray="3 4"
              />
              {(!bars || Math.abs(last - y) > 17) && (
                <text x={w - 2} y={y + 4} textAnchor="end">
                  {axis(v)}
                </text>
              )}
            </g>
          );
        })}
        {Array.from({ length: numX }, (_, i) => {
          const j = Math.round(((n - 1) * i) / (numX - 1));
          return (
            <text
              key={i}
              x={X(j)}
              y={h - 4}
              textAnchor={i === 0 ? "start" : i === numX - 1 ? "end" : "middle"}
            >
              {times.at(-1) - times[0] <= 86400
                ? clock(times[j])
                : times.at(-1) - times[0] > 31536000
                  ? when(times[j], { month: "short", year: "2-digit" })
                  : day(times[j])}
            </text>
          );
        })}
        {bars && !candles && (
          <Contours values={main.values} {...{end,base,top,low,high}}/>
        )}
        {bars?.map(([t, o, hi, lo, c, v], i) => {
          const up = c >= o,
            col = up ? "var(--mint)" : "var(--rose)",
            vh = (v / volume) * (base - top) * 0.22;
          return (
            <g key={i}>
              <rect
                x={X(i) - unit * 0.32}
                width={Math.max(0.5, unit * 0.64)}
                height={vh}
                y={base - vh}
                fill={col}
                opacity={candles ? .22 : .07}
              />
              {candles && (
                <g stroke={col}>
                  <line x1={X(i)} x2={X(i)} y1={Y(hi)} y2={Y(lo)} />
                  <rect
                    x={X(i) - unit * 0.28}
                    y={Math.min(Y(o), Y(c))}
                    height={Math.max(1, Math.abs(Y(c) - Y(o)))}
                    width={Math.max(0.4, unit * 0.56)}
                    fill={col}
                  />
                </g>
              )}
            </g>
          );
        })}
        {!candles &&
          series.map((s) => (
            <path
              key={s.name}
              fill="none"
              stroke={s.tint}
              strokeDasharray={s.dash}
              strokeWidth={bars ? 2.1 : 1.9}
              d={line(s)}
              strokeLinejoin="round"
              strokeLinecap="round"
            />
          ))}
        {bars && (
          <g>
            <line
              x1={0}
              x2={end + 5}
              y1={last}
              y2={last}
              stroke={main.tint}
              strokeDasharray="4 5"
              opacity=".55"
            />
            <circle
              r={7}
              cx={X(n - 1)}
              cy={last}
              fill={main.tint}
              opacity=".16"
            />
            <circle r={3.5} cx={X(n - 1)} cy={last} fill={main.tint} />
            <rect
              x={end + 4}
              y={last - 11}
              width={w - end - 4}
              height="22"
              rx="5"
              fill="var(--accent)"
            />
            <text
              x={(w + end + 4) / 2}
              y={last + 4}
              textAnchor="middle"
              style={{ fill: "var(--bg)", fontWeight: 650 }}
            >
              {marker}
            </text>
          </g>
        )}
        {idx !== null && (
          <g>
            <line
              x1={X(idx)}
              x2={X(idx)}
              y1={top}
              y2={base}
              stroke="#94a1b8"
              strokeDasharray="3 3"
            />
            {series.map((s) => (
              <circle
                key={s.name}
                cx={X(idx)}
                cy={Y(s.values[idx])}
                fill={s.tint}
                stroke="#0d131e"
                strokeWidth="2"
                r="5"
              />
            ))}
          </g>
        )}
      </svg>
      {idx !== null && (
        <div
          className="tooltip" role="status"
          tabIndex={series.length > 10 ? 0 : undefined}
          onPointerMove={e=>e.stopPropagation()}
          onPointerDown={e=>e.stopPropagation()}
          style={{
            left: Math.min(
              w - 180,
              Math.max(0, X(idx) + (X(idx) > w / 2 ? -180 : 10)),
            ),
          }}
        >
          {stamp(times[idx])}
          {series.map((s) => (
            <div key={s.name} style={{ color: s.tint }}>
              {s.name} · {percent ? pct(s.values[idx]) : formatMoney(currency)(s.values[idx])}
            </div>
          ))}
          {bars && (
            <div>
              {bars[idx][5] ? "Volume · " + fmt(bars[idx][5]) : t("Cotation")}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
function Market({ market, pair, setPair, state }) {
  const money=formatMoney(state.currency);
  const [range, setRange] = useState(24),
    [kind, setKind] = useState("line");
  const history = market[pair] || [], rows = history.slice(-range);
  const {live,value,time}=marketQuote(state,pair,history);
  const low=Math.min(...rows.map(r=>r[3])), high=Math.max(...rows.map(r=>r[2]));
  const volume=rows.reduce((sum,row)=>sum+row[5],0);
  const previous = history.at(-range-1);
  const showingLive = live && kind==="line" && rows.length && time > rows.at(-1)[0];
  const chartPrice = showingLive ? value : rows.at(-1)?.[4];
  const change = previous?.[4] > 0 && rows.at(-1)[0]-previous[0]===range*3600
    ? (chartPrice/previous[4]-1)*100 : null;
  const period=range===24?"24 h":range===168?t("7 j"):t("30 j");
  if (showingLive)
    rows.push([time, value, value, value, value, 0]);
  return (
    <section className="card market">
      {!hasBasket(state) && <Quotes {...{state,market,pair,setPair}}/>}
      <div className="row markethead">
        <h2 className="marketpair" aria-live="polite">
          {hasBasket(state) || !assetName(pair) ? pair : assetName(pair)+" / "+state.currency}
        </h2>
        <Tabs
          options={[
            [24, "24 h"],
            [168, t("7 j")],
            [720, t("30 j")],
          ]}
          value={range}
          onChange={setRange}
        />
      </div>
      {!rows.length ? (
        <Empty>{t("Charger l’historique Kraken avec la commande history.")}</Empty>
      ) : (
        <>
          <div className="row pricebar">
            <div className="caption">
              {hasBasket(state) && <strong>{money(chartPrice)} · </strong>}
              {change != null && <b className={color(change)}>{pct(change)} · {period} </b>}
              {(hasBasket(state) || kind==="candles") && <br/>}
              {(hasBasket(state) || kind==="candles" || change==null) && (showingLive ? t("Kraken · Prix médian en direct")
                : t("Kraken · Clôture du ") + stamp(rows.at(-1)[0]))}
            </div>
            <Tabs
              options={[
                ["line", <ChartSpline aria-label={t("Courbe")} size={17} />],
                [
                  "candles",
                  <CandlestickChart aria-label={t("Bougies")} size={17} />,
                ],
              ]}
              value={kind}
              onChange={setKind}
            />
          </div>
          <Plot currency={state.currency}
            series={[
              { name: pair, tint: "var(--mint)", values: rows.map((r) => r[4]) },
            ]}
            bars={rows}
            candles={kind === "candles"}
            times={rows.map((r) => r[0])}
          />
          <dl className="marketStats">
            <div><dt>{enUI?"Low":"Bas"} · {period}</dt><dd>{money(low)}</dd></div>
            <div><dt>{enUI?"High":"Haut"} · {period}</dt><dd>{money(high)}</dd></div>
            <div><dt>Volume · {period}</dt><dd>{fmt(volume,2)} {pair.split("/")[0]}</dd></div>
          </dl>
          <small className="caption">{enUI?"Closed hourly candles":"Bougies horaires clôturées"} · {Math.min(range,history.length)} / {range}</small>
        </>
      )}
    </section>
  );
}
function NewsWarning({ news, now, relay }) {
  const reason = relay?.preferred && ["waiting","quota","limited"].includes(news.status)
    ? t("Ollama disponible pour la prochaine collecte.") : {
    waiting: t("Classement différé pour respecter le quota OpenRouter."),
    paid_limit: language==="en"?"Daily paid call limit reached.":"Plafond quotidien des appels payants atteint.",
    pending: language==="en"?"Waiting for the next batch.":"Classement en attente du prochain lot.",
    quota: t("Quota quotidien d’appels OpenRouter atteint."),
    limited: t("OpenRouter limite temporairement les appels."),
    stale: t("Dernière collecte d’actualités trop ancienne."),
    starting: t("Première collecte d’actualités en cours."),
    error: t("Échec de la collecte ou du classement des actualités."),
  }[news.status] || t("Actualités indisponibles.");
  return (
    <div className="warning">
      <Radio size={16} />
      <div>
        {reason}{" "}
        {news.pending > 0 && (news.pending === 1 ? t("1 titre en attente. ") : news.pending + t(" titres en attente. "))}
        {news.retry_at > now && <>{t("Prochaine tentative prévue le")} {stamp(news.retry_at)}. </>}
        {t("Les achats sont suspendus pour Actualités et Complet. Les ventes et les stops restent actifs.")}
      </div>
    </div>
  );
}
function Agents({ state, pair, go, full = false }) {
  const [detail,inspect]=useState(null);
  const last = state.portfolios.at(-1)?.decisions[0],
    row = last?.detail[pair],
    pr = row?.probability,
    edge = row?.edge_pct;
  const current = state.news.items.filter(
    (i) => i.current && i.published > state.now - 21600,
  );
  const alert = Object.values(state.news.alerts).some(
    (a) => a.includes("MARKET") || a.includes(pair.split("/")[0]),
  );
  const tone = !state.news.healthy
    ? ({waiting: t("En attente"), quota: t("Quota atteint"), limited: t("Limité"), starting: t("Démarrage")}[state.news.status] || t("Indisponible"))
    : alert
      ? t("Négatif")
      : current.some(
            (i) =>
              i.tone === "positive" &&
              (i.assets.includes(pair.split("/")[0]) ||
                i.assets.includes("MARKET")),
          )
        ? t("Positif")
        : t("Neutre");
  const decision = row?.unavailable ? t("Indisponible") : !row
    ? t("En attente")
    : row.blocked
      ? t("Refusé")
      : row.proposed
        ? label(row.proposed)
        : t("Attente");
  return (
    <section className="card agents">
      <Head
        title={full ? (enUI ? "Analysis of " : "Analyse de ") + pair : t("Agents IA")}
        action={full ? null : t("Détails")}
        onClick={() => go("agents")}
      />
      <div className="agent">
        <div className="agenttitle">
          <Tile icon={BrainCircuit} tint="#ae94ff" />
          <div>
            <h3>{enUI ? "Chance of a rise" : "Probabilité de hausse"}</h3>
            <span>{enUI ? "Over 24 hours" : "Sur 24 heures"}</span>
          </div>
          <b className="violet">{pr == null ? "—" : fmt(pr * 100, 1) + " %"}</b>
        </div>
        <div className="meter">
          <div style={{ width: (pr || 0) * 100 + "%" }} />
        </div>
        {full && (
          <p>
            {t("Le modèle estime la probabilité de hausse de")} {pair} {t("à partir de huit indicateurs. La variante Direction exige plus de 50 %.")}
          </p>
        )}
      </div>
      <div className="agent">
        <div className="agenttitle">
          <Tile icon={Radio} tint="#60b6fa" />
          <div>
            <h3>Sentiment</h3>
            <span>
              {current.length} {language==="en"?"headline":"titre"}{current.length === 1 ? "" : "s"} {t("sur 6 h")}
            </span>
          </div>
          <Badge
            tone={
              tone === t("Négatif")
                ? "red"
                : tone === t("Positif")
                  ? "green"
                  : !state.news.healthy
                    ? "amber"
                    : ""
            }
          >
            {tone}
          </Badge>
        </div>
        {full && (
          <p>
            {providerTitle(state)} {t("· Dernière collecte")}{" "}
            {stamp(state.news.checked)}{t(". Une alerte négative ou une collecte indisponible bloque les achats des variantes Actualités et Complet.")}
            {state.news.symbols?.length
              ? t(" Le filtre classe les titres pour les ") + state.news.symbols.length + t(" cryptos. Une alerte négative dure de 1 à 6 heures après publication.")
              : state.mode === "multi" && t(" Les autres cryptos sont repérées localement dans les titres par nom, symbole et mots-clés.")}
          </p>
        )}
      </div>
      <div className="agent">
        <div className="agenttitle">
          <Tile icon={Orbit} tint="#43dfb5" />
          <div>
            <h3>{t("Décision")}</h3>
            <span>{t("Marge nette")} {edge == null ? "—" : pct(edge)}</span>
          </div>
          <Badge
            tone={
              decision === t("Attente")
                ? "amber"
                : decision === t("Refusé")
                  ? "red"
                  : ""
            }
          >
            {decision}
          </Badge>
        </div>
        {full && (row?.unavailable ? <p>{t("Cotation ou historique indisponible")}</p> :
          <p>
            {t("Variante Complet · signal technique")} {row?.signal ? label(row.signal) : t("Aucun")}.{" "}
            {(row?.blocked && t(row.blocked)) ||
              (!row?.proposed && row?.signal === "vente"
                ? t("Aucune position à vendre.")
                : t("Seuil après coûts de ") + fmt(state.margin) + " %.")}
          </p>
        )}
      </div>
      {full && row && <button className="link auditlink" onClick={()=>inspect({pair,hour:last.hour,name:"complet"})}>
        {t("Comprendre la décision ·")} {pair}<ArrowRight size={14}/>
      </button>}
      {detail && <Modal close={()=>inspect(null)}><Decision state={state} row={detail}/></Modal>}
      <div className="agentfoot">
        <Clock3 size={14} />
        {last
          ? t("Dernière décision · ") + stamp(last.ts)
          : t("Aucune décision enregistrée")}
      </div>
    </section>
  );
}
function PortfolioTable({ state, select, go, full }) {
  const money=formatMoney(state.currency);
  return (
    <section className={full ? "card portfolios detailed" : "card portfolios"}>
      <Head
        title={full ? (enUI ? "Net results by strategy" : "Résultats nets par variante") : (enUI?"Strategies":"Stratégies")}
        hint={state.portfolios.length || null}
        action={full ? null : t("Tout voir")}
        onClick={() => go("portefeuilles")}
      />
      {state.portfolios.length ? (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>{t("Variante")}</th>
                <th>{t("Valeur")}</th>
                <th>{t("Perf. nette")}</th>
                {full && <th>{t("Exposition")}</th>}
                <th>Positions</th>
                {full && (
                  <>
                    <th>{t("Ventes")}</th>
                    <th>{t("Frais")}</th>
                  </>
                )}
                <th />
              </tr>
            </thead>
            <tbody>
              {state.portfolios.map((p, i) => {
                const change = (p.equity / p.settings.capital - 1) * 100;
                return (
                  <tr className="action" key={p.name} onClick={() => select(i)}>
                    <td>
                      <button className="walletname">
                        <Tile tint={palette[i]} icon={icons[i]} />
                        {label(p.name)}
                        {(p.halted || p.daily) && (
                          <CircleAlert
                            className="amber"
                            aria-label={t("Suspension automatique")}
                            size={15}
                          />
                        )}
                      </button>
                    </td>
                    <td data-label={t("Valeur")}>{money(p.equity, 2)}</td>
                    <td data-label={t("Perf. nette")} className={color(change)}>{pct(change)}</td>
                    {full && (
                      <td data-label={t("Exposition")}>
                        {fmt(((p.equity - p.cash) * 100) / p.equity, 1)} %
                      </td>
                    )}
                    <td data-label={t("Positions")}>{Object.keys(p.positions).length}</td>
                    {full && (
                      <>
                        <td data-label={t("Ventes")}>{p.trades}</td>
                        <td data-label={t("Frais")}>{money(p.fees, 2)}</td>
                      </>
                    )}
                    <td>
                      <ChevronRight size={16} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty>{t("Nouvelle session disponible dans Paramètres.")}</Empty>
      )}
    </section>
  );
}
function WalletDetail({ p, index, currency }) {
  const money=formatMoney(currency);
  const pos = Object.entries(p.positions);
  return (
    <>
      <div className="row">
        <div className="walletname">
          <Tile icon={icons[index]} tint={palette[index]} />
          <h2>{label(p.name)}</h2>
        </div>
        <Badge tone={p.halted || p.daily ? "amber" : ""}>
          {p.halted
            ? t("Suspension sur recul")
            : p.daily
              ? t("Pause du jour")
              : "Simulation"}
        </Badge>
      </div>
      <p>
        {details[index]} · {stamp(p.valued_at)}
      </p>
      <div className="metrics">
        {[
          [t("Valeur"), money(p.equity, 2)],
          [t("Liquidités"), money(p.cash, 2)],
          [t("Frais"), money(p.fees, 2)],
          [t("Résultat"), money(p.equity - p.settings.capital, 2)],
        ].map(([k, v]) => (
          <div key={k}>
            {k}
            <strong>{v}</strong>
          </div>
        ))}
      </div>
      <h3>{t("Positions ouvertes")}</h3>
      {!pos.length ? (
        <Empty>{t("Aucune position ouverte")}</Empty>
      ) : (
        pos.map(([pair, entry]) => (
          <div className="entry" key={pair}>
            {pair} · {entry.qty} {t("unités")}
            <p>
              {t("Entrée")} {money(entry.entry)} · Stop {money(entry.stop)} {t("· Risque")}{" "}
              {money(entry.risk, 2)}
            </p>
          </div>
        ))
      )}
      <h3>{t("Dernières décisions")}</h3>
      {p.decisions.length ? (
        p.decisions.slice(0, 4).map((d) => (
          <div className="entry" key={d.hour}>
            {stamp(d.ts)}
            {Object.keys(d.detail).map((pair) => (
              <p key={pair}>
                {pair} · {explain(d.detail[pair])}
              </p>
            ))}
          </div>
        ))
      ) : (
        <Empty>{t("Aucune décision enregistrée")}</Empty>
      )}
    </>
  );
}
function Wallets({ state, select }) {
  const ps = state.portfolios;
  const indexed = ps.map(
    (p) => new Map(p.curve.map(([t, v]) => [Math.floor(t / 3600) * 3600, +v])),
  );
  const hours = ps.length
    ? [...indexed[0].keys()].filter((h) => indexed.every((m) => m.has(h)))
    : [];
  return (
    <>
      <PortfolioTable full state={state} select={select} />
      <div className="helpbar"><a href="#documentation/portefeuilles"><BookOpen size={16}/>{t("Comprendre les cinq portefeuilles")}</a></div>
      {ps.length > 0 && (
        <section className="card performance">
          <Head title={t("Évolution du capital")} />
          <div className="legend">
            {ps.map((p, i) => (
              <span key={p.name} style={{ "--dot": palette[i] }}>
                {label(p.name)}
              </span>
            ))}
          </div>
          <Plot currency={state.currency}
            times={hours}
            series={ps.map((p, i) => ({
              name: label(p.name),
              tint: palette[i],
              values: hours.map((t) => indexed[i].get(t)),
            }))}
          />
        </section>
      )}
    </>
  );
}
function News({ state, go, full = false }) {
  const [filter, setFilter] = useState("all");
  const items = state.news.items
    .filter((i) => filter === "all" || i.tone === filter)
    .sort((a, b) => (full ? 0 : Number(b.current) - Number(a.current)));
  return (
    <section className="card news">
      <Head
        title={full ? t("Titres analysés") : t("Actualités")}
        action={full ? (state.relay ? t("Gérer les sources") : null) : t("Tout voir")}
        onClick={() => full?go("parametres","sources"):go("actualites")}
      />
      {full && (
        <div className="toolbar">
          <Tabs
            value={filter}
            onChange={setFilter}
            options={[
              ["all", t("Tous")],
              ["negative", t("Négatifs")],
              ["neutral", t("Neutres")],
              ["positive", t("Positifs")],
            ]}
          />
          <span className="caption">
            {state.news.quota && (
              <>OpenRouter · {state.news.quota.used}/{state.news.quota.limit} {t("appels partagés ce jour (UTC) ·")} </>
            )}
            {t("Dernière collecte ·")} {stamp(state.news.checked)}
          </span>
        </div>
      )}
      {full && state.news.sources?.length > 0 && (
        <div className="source-list">
          <h3>{t("Sources · titres retenus sur 6 h avant dédoublonnage")}</h3>
          <div>
            {state.news.sources.map(s => (
              <div key={s.source}>
                <b>{s.name}</b>
                <span className="caption">{t(s.kind)} · {clock(s.checked)}</span>
                <span className={s.healthy ? "" : "amber"}>
                  {s.healthy ? s.relevant + " sur " + s.recent : t("Échec de lecture")}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
      {(full ? items : items.slice(0, 3)).map((i) => (
        <a
          key={i.id}
          className="headline"
          href={i.url.startsWith("https://") ? i.url : undefined}
          target="_blank"
          rel="noopener noreferrer"
        >
          <div className="byline">
            <b>
              {label(source(i))}
              {!full && !i.current && <small> · Archive</small>}
            </b>
            <span>·</span>
            {rel(i.published, state.now)}
            <span className={"tone " + i.tone}>{label(i.tone)}</span>
          </div>
          <div className="newsTitle">
            {i.title}
            {full && <ExternalLink size={14} />}
          </div>
          {full && (
            <div className="caption">
              {i.classifier && i.classifier + " · "}
              {i.assets.join(" · ") || t("Sans actif associé")} ·{" "}
              {i.impact ? <>{t("Impact estimé")} {({low:"faible", medium:t("modéré"), high:t("élevé")})[i.impact]} · {i.hours} h
                {i.tone === "negative" && (state.news.alerts[i.id] ? t(" · Alerte active") : state.now >= i.published + 3600*i.hours ? t(" · Alerte expirée") : "")}
              </> : i.model} ·{" "}
              {i.current ? t("Source configurée") : "Archive"} {t("· Reçu le")}{" "}
              {stamp(i.received)}
            </div>
          )}
        </a>
      ))}
      {!items.length && <Empty>{t("Aucun titre pour ce filtre")}</Empty>}
    </section>
  );
}
function explain(r) {
  if (r.unavailable) return t("Cotation ou historique indisponible");
  return r.blocked
    ? t("Achat bloqué · ") + t(r.blocked)
    : r.proposed
      ? label(r.proposed) + t(" proposé")
      : r.signal === "vente"
        ? t("Aucune position à vendre")
        : r.signal === "achat"
          ? t("Position déjà ouverte")
          : t("Aucun signal");
}
function useRead(path, version=0){
  const [result,set]=useState(null);
  useEffect(()=>{
    let live=true;
    const save=data=>{ if(live) set({path,version,data}); };
    api(path).then(save).catch(e=>save({error:e.message}));
    return ()=>{live=false};
  },[path,version]);
  return result?.path===path && result.version===version ? result.data : null;
}
function Decision({state,row}){
  const money=formatMoney(state.currency);
  const {name,pair,hour}=row;
  const data=useRead("decision?"+new URLSearchParams({key:state.key,name,pair,hour}));
  if(!data || data.error)return <Empty>{data?.error || t("Lecture de la décision…")}</Empty>
  const d=data.detail, filtered=["complet","actualités"].includes(name);
  return <div className="audit">
    <h2>{pair} · {label(name)}</h2><p className="caption">{stamp(data.ts)} · {label(state.key.split("/")[1])}</p>
    <div className="verdict">{data.events.length?data.events.map((e,i)=><div key={i}>{label(e.action)} · {t(e.reason)}{+e.qty>0 && <p>{e.qty} {t("à")} {money(e.price)} {t("· frais")} {money(e.fee, 2)}</p>}</div>):d.forwarded?t("Ordre transmis sans exécution enregistrée"):explain(d)}</div>
    {!d.unavailable && <>
    {[[t("Signal technique"),d.signal?label(d.signal):t("Aucun")],[t("Hausse à 24 h"),fmt(d.probability*100,1)+" %"],[t("Marge nette estimée"),pct(d.edge_pct)],[t("Seuil de marge"),fmt(state.margin)+" %"],[t("Modèle prédictif"),d.ml||t("Version non enregistrée")],[t("Filtre actualités"),!filtered?t("Non utilisé"):d.alerts===null || d.blocked==="actualités indisponibles"?t("Indisponible"):data.articles.length?t("Alerte négative"):d.alerts?t("Aucune alerte"):t("Historique partiel")]].map(([k,v])=><div className="kv" key={k}>{k}<b>{v}</b></div>)}
    <p>{({référence:t("Seul le signal technique intervient avant les contrôles de risque."),direction:t("Le filtre de direction vérifie la probabilité de hausse."),coûts:t("La marge nette doit dépasser le seuil."),actualités:t("Une alerte négative peut bloquer un achat."),complet:t("Les filtres de marge et d’actualités s’appliquent aux achats.")})[name]}</p>
    {data.articles.map(a=><a target="_blank" rel="noopener noreferrer" key={a.url} href={a.url.startsWith("https://")?a.url:undefined}>{a.title}<p>{a.provider||t("Modèle non archivé")} · {stamp(a.published)}</p></a>)}
    </>}
  </div>
}
function AlertReview({state}){
  const rows=useRead("alerts?key="+encodeURIComponent(state.key),state.news.checked);
  const [group,setGroup]=useState("model");
  const grouped=new Map();
  if(Array.isArray(rows))for(const item of rows){
    const key=item[group], g=grouped.get(key)||{key,n:0,negative:0,sum:0};
    g.n+=item.count; g.negative+=item.down; g.sum+=item.change*item.count; grouped.set(key,g)
  }
  return <section className="card">
    <Head title={t("Bilan des titres négatifs")} hint={modes[state.mode]}/>
    <div className="toolbar"><Tabs value={group} onChange={setGroup} options={[["model",t("Par modèle")],["url",t("Par source")]]}/></div>
    {!grouped.size?<Empty>{rows?.error||t("Aucun titre négatif avec six heures de recul sur ce panier.")}</Empty>:
      <div className="scroll"><table><thead><tr><th>{group==="model"?t("Modèle"):"Source"}</th><th>{t("Titres")}</th><th>{t("Suivis d’une baisse")}</th><th>{t("Variation moyenne à 6 h")}</th></tr></thead>
      <tbody>{[...grouped.values()].sort((a,b)=>b.negative/b.n-a.negative/a.n).map(g=><tr key={g.key}><td>{group==="url"?state.news.sources?.find(s=>s.source===g.key)?.name||g.key:g.key}</td><td>{g.n}</td><td>{fmt(100*g.negative/g.n,1)} %</td><td>{pct(g.sum/g.n)}</td></tr>)}</tbody></table></div>}
    <p className="fine">{modes[state.mode]} {t("· clôture horaire suivant le classement puis six heures plus tard. Moyenne des actifs concernés, y compris les titres en observation. Les modèles ont traité des titres différents. Les anciennes analyses peuvent indiquer uniquement le fournisseur.")}</p>
  </section>
}
function Comparison({state}){
  const [keys,choose]=useState(()=>[state.key,...state.sessions.filter(k=>k!==state.key)].filter(Boolean).slice(0,2)),
    [hours,period]=useState(24),[muted,mute]=useState([]),[variant,filter]=useState("all");
  const data=useRead("compare?"+new URLSearchParams({keys:keys.join(","),hours}),Math.floor(state.now/3600));
  const title=k=>modes[state.modes[k]]+" · "+sessionTitle(state,k)+" · "+(state.baskets?.[k]?.[0]?.split("/")[1]||"EUR");
  const rows=(data?.rows||[]).filter(r=>variant==="all"||r.name===variant||r.name==="conservation").map(r=>{
    const no=keys.indexOf(r.key)+1;
    return {...r,id:r.key+r.name,short:no+" · "+label(r.name),tint:[...palette,"#a2b3c9"][r.name==="conservation"?5:state.portfolios.findIndex(p=>p.name===r.name)], no}
  });
  const visible=rows.filter(r=>!muted.includes(r.id)), selected=visible.length?visible:rows, times=data?.times||[];
  return <>
    <section className="card compare">
      <Head title={t("Performance nette")} hint={t("En %")}/>
      <div className="toolbar"><Tabs value={hours} onChange={period} options={[[24,"24 h"],[168,t("7 j")],[720,t("30 j")]]}/>
        <Select label={t("Variante")} list={[["all",t("Toutes les variantes")],...state.portfolios.map(p=>[p.name,label(p.name)])]} value={variant} onChange={v=>{filter(v);mute([])}}/></div>
      <details className="comparisonchoice"><summary>{t("Courbes à comparer ·")} {keys.length} session{keys.length>1?"s":""}</summary>
      <div className="choices">{[...keys,...state.sessions.filter(k=>!keys.includes(k))].map(k=><button key={k} aria-label={title(k)} aria-pressed={keys.includes(k)} disabled={keys.includes(k)?keys.length===1:keys.length>=4} onClick={()=>{choose(keys.includes(k)?keys.filter(x=>x!==k):[...keys,k]);mute([])}}>{keys.includes(k)?<b>{keys.indexOf(k)+1}</b>:<Plus size={14}/>}{title(k)}</button>)}</div></details>
      <div className="comparelegend">{keys.map((k,i)=><span key={k}><b>{i+1}</b>{title(k)}</span>)}</div>
      {!rows.length?<Empty>{data?.error||(!data?t("Chargement…"):t("Deux relevés communs sont nécessaires. Retire les sessions sans historique."))}</Empty>:<>
        <p className="fine">{stamp(times[0])} → {stamp(times.at(-1))} · {times.length} {t("relevés communs ·")} {times.length < hours+1?t("Historique partiel"):t("Période complète")}</p>
        <Plot percent times={times} series={selected.map(r=>({name:r.short,values:r.values,tint:r.tint,dash:["","6 4","2 4","9 3 2 3"][r.no-1]}))}/>
        <p className="fine">{t("Sélectionne les lignes du tableau pour masquer ou afficher une courbe. Le numéro identifie la session.")}</p>
      </>}
    </section>
    {!!rows.length && <section className="card"><Head title={t("Classement par rendement net")}/>
      <div className="scroll"><table className="ranking"><thead><tr>{[t("Session · portefeuille"),t("Rendement"),t("Repli max."),t("Opérations"),t("Ventes gagnantes"),t("Frais")].map(x=><th key={x}>{x}</th>)}</tr></thead>
        <tbody>{rows.map(r=><tr key={r.id}>
          <td><button aria-pressed={!muted.includes(r.id)} disabled={selected.length===1&&selected[0]===r} onClick={()=>mute(muted.includes(r.id)?muted.filter(x=>x!==r.id):[...muted,r.id])}><i style={{borderColor:r.tint,borderStyle:r.no===1?"solid":r.no===2?"dashed":"dotted"}}/>{r.short}</button></td>
          <td data-label={t("Rendement")} className={color(r.values.at(-1))}>{pct(r.values.at(-1))}</td><td data-label={t("Repli max.")}>{pct(r.draw)}</td><td data-label={t("Opérations")}>{r.count??"—"}</td><td data-label={t("Ventes gagnantes")}>{r.win==null?"—":fmt(r.win,1)+" % · "+r.closed+(enUI?" sales":" ventes")}</td><td data-label={t("Frais")}>{r.fees==null?"—":formatMoney(state.baskets?.[r.key]?.[0]?.split("/")[1])(r.fees, 2)}</td>
        </tr>)}</tbody></table></div>
        <p className="fine">{t("Base au premier relevé commun. Le repli maximal est calculé sur les valeurs horaires. Le taux de réussite porte sur les ventes clôturées, frais inclus. Achat-conservation simule une répartition égale entre actifs avec frais et glissement à l’entrée et à la sortie, hors spread. La référence est omise si les cours sont incomplets.")}</p>
    </section>}
    <AlertReview state={state}/>
  </>
}
function SourceManager({state,refresh}){
  const [version,inc]=useState(0),data=useRead("sources",version);
  const [channel,change]=useState("rss"),[url,setUrl]=useState(""),[name,setName]=useState(""),[error,fail]=useState(""),[pending,wait]=useState(false),[remove,confirm]=useState(null);
  async function save(s,action="update"){
    wait(true);fail("");
    try{
      const {channel,name,url,weight,enabled}=s;
      await api("sources",{channel,name,url,weight,enabled,action},state.token);
      if(action==="add"){setUrl("");setName("")}
      confirm(null);inc(n=>n+1);await refresh()
    }catch(e){fail(e.message)}finally{wait(false)}
  }
  if(!data||data.error)return <Empty>{data?.error||t("Lecture des sources…")}</Empty>
  return <div className="stack">
    <section className="card padded sourceset">
      <h2>{t("Ajouter une source")}</h2>
      <p>{t("Les nouvelles sources restent désactivées jusqu’à ton choix. Collecte toutes les dix minutes pour les deux modes.")}</p>
      <form onSubmit={e=>{e.preventDefault();save({name,url,channel,weight:1,enabled:false},"add")}}>
        <select aria-label={t("Type de source")} value={channel} onChange={e=>{change(e.target.value);setUrl("")}}><option value="rss">{t("RSS ou Atom")}</option><option value="telegram">Telegram</option><option value="x">X</option></select>
        <input required aria-label={t("Adresse de la source")} placeholder={channel==="rss"?"https://…/feed":t("@compte ou lien public")} maxLength={512} value={url} onChange={e=>setUrl(e.target.value)}/>
        <input aria-label={t("Nom de la source")} maxLength={60} placeholder={t("Nom facultatif")} value={name} onChange={e=>setName(e.target.value)}/>
        <button disabled={pending} className="primary"><Plus size={16}/>{t("Ajouter")}</button>
      </form>
      <p>{data.x?t("API X configurée. L’activation d’un compte peut entraîner des frais."):t("X nécessite un jeton API côté serveur. Les comptes peuvent être préparés hors ligne.")} {t("Telegram utilise les aperçus publics.")}</p>
      <div className="helpbar"><a href="#documentation/x"><BookOpen size={16}/>{language==="en"?"Connect the X API":"Connecter l’API de X"}</a></div>
    </section>
    {error && <div role="alert" className="warning">{error}</div>}
    <section className="card"><Head title={t("Sources et fiabilité")} hint={data.items.filter(s=>s.enabled).length+" "+t("actives")}/>
    <p className="fine">{t("Observation conserve les titres sans bloquer les achats. Standard applique les alertes. Renforcée double la durée des nouvelles alertes, dans la limite de six heures. Un flux actif avec alertes en échec suspend les achats des variantes Actualités et Complet.")}</p>
    {data.items.map(s=>{
      const check=state.news.sources?.find(x=>x.source===s.url);
      return <div className="sourceedit" key={s.url}>
        <button className="ctswitch" role="switch" aria-label={s.name} aria-checked={s.enabled} disabled={pending||s.channel==="x"&&!data.x&&!s.enabled} onClick={()=>save({...s,enabled:!s.enabled})}><span/></button>
        <div><strong>{s.name}</strong> <span className="caption">· {t(s.kind)}</span>
        <p>{s.note||s.url}</p>{s.note&&<p>{s.url}</p>}</div>
        <span className={s.enabled?check?.healthy?"green":"amber":"caption"}>{!s.enabled?s.note?"Suggestion":t("Désactivée"):!check?t("En attente"):check.healthy?t("Disponible"):t("Erreur")}</span>
        <select aria-label={t("Fiabilité ")+s.name} value={s.weight} disabled={pending} onChange={e=>save({...s,weight:+e.target.value})}><option value={1}>Observation</option><option value={2}>Standard</option><option value={3}>{t("Renforcée")}</option></select>
        <button aria-label={t("Supprimer ")+s.name} onClick={()=>confirm(s)} disabled={pending}><Trash2 size={16}/></button>
      </div>
    })}</section>
    {remove&&<Modal close={()=>confirm(null)}><h2>{t("Supprimer")} {remove.name} ?</h2><p>{t("Les titres déjà enregistrés resteront archivés.")}</p><div className="dialogactions"><button onClick={()=>confirm(null)}>{t("Annuler")}</button><button className="red" onClick={()=>{save(remove,"delete");confirm(null)}}>{t("Supprimer")}</button></div></Modal>}
  </div>
}
function FreqtradeStatus({data}){
  if(!data)return null;
  if(data.error)return <section className="card"><Head title="Freqtrade"/><p className="fine">{t("Rapport de simulation illisible.")}</p></section>;
  const labels={achat:t("Achat"),vente:t("Vente"),wait:t("Attente"),unavailable:t("Données indisponibles")};
  return <section className="card ftPanel">
    <Head title="Freqtrade" hint={"Kraken · "+t("Simulation indépendante")}/>
    <div className="service">
      <b>{t("Croisement")} · 1 h · {data.version}</b>
      <span className={data.fresh?"green":"amber"}>{data.fresh?t("Rapport reçu"):t("Dernier rapport périmé")} · {dateTime(data.updated)}</span>
    </div>
    <dl className="ftMetrics">
      <div><dt>{t("Capital initial")}</dt><dd>{money(data.initial,2)}</dd></div>
      <div><dt>{t("Disponible")}</dt><dd>{money(data.cash,2)}</dd></div>
      <div><dt>{t("Résultat réalisé")}</dt><dd className={color(data.realized)}>{money(data.realized,2)}</dd></div>
    </dl>
    {data.markets.map(m=>{
      const position=data.positions.find(p=>p.pair===m.pair);
      return <div key={m.pair} className="ftMarket">
        <b>{m.pair}</b>
        <span>{t("Clôture")} · {m.close==null?"—":money(m.close,2)}<small>{m.hour?dateTime(m.hour):"—"}</small></span>
        <span>{t("Signal")} · {data.fresh?labels[m.signal]:"—"}</span>
        <span>{position?<>{enUI?"Stake":"Mise"} · {money(position.stake,2)}<small>{t("Entrée")} · {money(position.price,2)}</small><small>{dateTime(position.since)}</small></>:t("Aucune position")}</span>
      </div>
    })}
    {!!data.closed.length&&<>
      <Head title={t("Dernières ventes · 30 jours")}/>
      {data.closed.map((sale,i)=><div className="service" key={i}><b>{sale.pair}</b><span>{dateTime(sale.ts)}</span><strong className={color(sale.profit)}>{money(sale.profit,2)}</strong></div>)}
    </>}
    <p className="fine">{t("Un signal ne confirme pas une exécution. La pause de la session ne contrôle pas ce bot.")} <a href="#documentation/freqtrade">{t("Fonctionnement du bot")}</a></p>
  </section>
}

function ServiceStatus({state}){
  const r=state.relay,n=state.news;
  const fresh=state.pairs.filter(p=>state.quotes[p]&&state.now-state.quotes[p].timestamp<=+state.settings.max_age_seconds);
  return <section className="card"><Head title={enUI ? "Tracking and analysis" : "Suivi et analyse"}/>
    <p className="fine">{t("Dernière vérification ·")} {stamp(state.now)}</p>
    {[
      ["Simulation",state.active?"Active":t("Arrêtée"),state.active],
      ["Kraken",fresh.length+" / "+state.pairs.length+t(" cotations fraîches"),fresh.length===state.pairs.length],
      [t("Actualités"),n.healthy?t("Collecte réussie · ")+stamp(n.checked):t("Filtre en attente"),n.healthy],
      ...(r?[["Ollama",!r.enabled?t("Désactivé"):r.online?r.model+" · "+(r.host===r.tail?"Tailscale":t("Réseau local")):t("Indisponible"),r.online]]:[]),
      ...(state.router?.paid?[["OpenRouter",state.router.model+" · "+(n.paid_calls||0)+(language==="en"?" paid calls":" appels payants"),state.openrouter_configured&&n.paid_calls<state.router.paid_limit]]:[]),
      ...(n.quota?[["OpenRouter",n.quota.used+" / "+n.quota.limit+t(" appels UTC"),state.openrouter_configured&&n.quota.used<n.quota.limit]]:[]),
      
    ].map(([name,value,ok],i)=><div className="service" key={i}><b>{name}</b><span className={ok?"green":"amber"}>{value}</span></div>)}
    {!!n.sources?.length && <Head title={enUI ? "News feeds" : "Flux d’actualités"}/>}
    {(n.sources||[]).map(s=><div className="service" key={s.name}><b>{s.name}</b>
      <span>{stamp(s.checked)} · <strong className={s.healthy?"green":"amber"}>{s.healthy?t("Disponible"):t("Échec")}</strong></span>
    </div>)}
  </section>
}

function Journal({ state, agents = false }) {
  const money=formatMoney(state.currency);
  const [detail,inspect]=useState(null), [asset,setAsset]=useState("all");
  const [which, setWhich] = useState("all"),
    [type, setType] = useState("all"),
    [limit, setLimit] = useState(40);
  const rows = state.portfolios
    .flatMap((p) => [
      ...p.decisions.flatMap((d) =>
        Object.entries(d.detail).map(([pair, r]) => ({
          name: p.name,
          ts: d.ts, hour:d.hour,
          pair,
          action: r.blocked ? "bloqué" : "décision",
          description: explain(r),
          metric: r.unavailable ? "—" : fmt(r.probability * 100, 1) + " % · " + pct(r.edge_pct),
        })),
      ),
      ...p.history.map((e) => ({
        name: p.name,
        ts: e.ts,
        pair: e.pair,
        action: e.action,
        description: t(e.reason),
        metric: +e.qty ? e.qty + t(" à ") + money(e.price) : "—",
      })),
    ])
    .filter(
      (r) =>
        (which === "all" || which === r.name) && (asset==="all" || asset===r.pair) &&
        (agents
          ? r.action === "décision" || r.action === "bloqué"
          : type === "all" || type === r.action),
    )
    .sort((a, b) => b.ts - a.ts);
  return (
    <section className="card">
      <Head
        title={agents ? t("Décisions horaires") : t("Activité des portefeuilles")}
        hint={rows.length || null}
      />
      <div className="toolbar">
        <Select
          label={t("Portefeuille")}
          value={which}
          onChange={setWhich}
          list={[
            ["all", t("Tous les portefeuilles")],
            ...state.portfolios.map((p) => [p.name, label(p.name)]),
          ]}
        />
        <Select label={t("Paire")} value={asset} onChange={setAsset} list={[["all",t("Toutes les paires")],...state.pairs.map(p=>[p,p])]}/>
        {!agents && (
          <Select
            label={t("Événement")}
            value={type}
            onChange={setType}
            list={[
              ["all", enUI ? "All events" : "Tout le journal"],
              ...["achat", "vente", "refus", "pause", "bloqué", "décision"].map(
                (s) => [s, label(s)],
              ),
            ]}
          />
        )}
      </div>
      {agents && <p className="fine">{t("Clique sur une paire pour consulter la décision et les éventuels articles associés.")}</p>}
      {rows.length ? (
        <div className="scroll">
          <table className="events">
            <thead>
              <tr>
                {[
                  "Date",
                  t("Variante"),
                  t("Paire"),
                  t("Événement"),
                  t("Motif"),
                  agents ? t("Hausse · Marge") : t("Estimation ou exécution"),
                ].map((k) => (
                  <th key={k}>{k}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.slice(0, limit).map((r, i) => (
                <tr key={i}>
                  <td>{stamp(r.ts)}</td>
                  <td>{label(r.name)}</td>
                  <td>{r.hour?<button className="link" onClick={()=>inspect(r)}>{r.pair}<ChevronRight size={13}/></button>:r.pair||"—"}</td>
                  <td>
                    <Badge
                      tone={
                        ["refus", "bloqué"].includes(r.action) ? "amber" : ""
                      }
                    >
                      {label(r.action)}
                    </Badge>
                  </td>
                  <td>{r.description}</td>
                  <td>{r.metric !== "—" && r.hour && <span className="metric-label">{enUI ? "Rise · margin" : "Hausse · marge"} </span>}{r.metric}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty>{t("Aucun événement correspondant")}</Empty>
      )}
      {detail&&<Modal close={()=>inspect(null)}><Decision state={state} row={detail}/></Modal>}
      {rows.length > limit && (
        <button className="more" onClick={() => setLimit(limit + 40)}>
          {t("Afficher la suite")}
        </button>
      )}
    </section>
  );
}
const fields = [
  ["capital", t("Capital initial"), "€"],
  ["max_eur", t("Plafond engagé"), "€"],
  ["trade_pct", t("Risque par achat"), "%"],
  ["total_risk_pct", t("Risque cumulé"), "%"],
  ["exposure_pct", t("Exposition totale"), "%"],
  ["asset_pct", t("Exposition par actif"), "%"],
  ["daily_pct", t("Perte journalière"), "%"],
  ["drawdown_pct", t("Recul depuis le sommet"), "%"],
  ["stop_pct", t("Distance du stop"), "%"],
];
const automatic="openrouter/free";
function RouterSettings({state,refresh,notify,onPaid}) {
  const cfg=state.router, quota=state.news.quota;
  const [cap,setCap]=useState(String(cfg.paid_limit??50));
  const [rev,retry]=useState(0),catalog=useRead("openrouter/models",rev);
  const [mode,setMode]=useState(cfg.paid?"paid":cfg.model===automatic?"auto":"free"),
    [choice,setChoice]=useState(cfg.model), [query,setQuery]=useState(""),
    [confirm,approve]=useState(false),[busy,setBusy]=useState(false),
    [change,changeKey]=useState(!state.openrouter_configured),[reset,restore]=useState(false),
    [error,setError]=useState("");
  const input=useRef(null);
  const model=mode==="auto"?automatic:choice;
  const list=Array.isArray(catalog)?catalog:[];
  const options=list.filter(x=>x.free===(mode==="free") && (x.id===choice||x.id.toLowerCase().includes(query.toLowerCase())));
  const selected=options.find(x=>x.id===choice);
  const dirty=change||reset||model!==cfg.model||(mode==="paid"&&+cap!==(cfg.paid_limit??50));
  const requiresConsent=mode==="paid" && dirty;
  function selectMode(next){
    setMode(next);onPaid(next==="paid");approve(false);setQuery("");setError("");
    setChoice(next==="auto"?automatic:next===(cfg.paid?"paid":"free")&&cfg.model!==automatic?cfg.model:"");
  }
  async function save(e){
    e.preventDefault();setBusy(true);setError("");
    try{
      await api("openrouter",{model,paid_limit:mode==="paid"?+cap:undefined,key:change?input.current.value.trim():"",reset,paid:requiresConsent&&confirm},state.token);
      changeKey(false);restore(false);approve(false);
      await refresh();notify(t("OpenRouter enregistré"));
    }catch(err){setError(err.message)}finally{setBusy(false)}
  }
  return <form className="card setup routerform" onSubmit={save}>
    <div className="setuphead">
      <div className="setupicon"><Network size={20}/></div>
      <div className="flex"><h2>OpenRouter</h2><p>{state.relay.enabled?t("Secours automatique"):t("Fournisseur principal")}</p></div>
      <span className={cfg.paid?"amber":"freechip"}>{cfg.paid?t("Payant"):t("Gratuit")}</span>
    </div>
    <fieldset disabled={busy}>
      <div className="row"><h3>{t("Clé API")}</h3>
        {state.openrouter_configured&&<button type="button" className="testlink" onClick={()=>{changeKey(!change);restore(false);setError("")}}>{change?t("Annuler"):t("Remplacer la clé")}</button>}
      </div>
      {change?<label className="modelpick"><input ref={input} aria-label={t("Clé API OpenRouter")} type="password" autoComplete="new-password" maxLength={512} required placeholder="sk-or-…"/>
        <p>{t("La nouvelle clé sera vérifiée avant le remplacement.")}</p></label>:
        <p className="keyinfo"><CircleCheck size={14}/>{cfg.override?t("Clé personnalisée enregistrée"):t("Clé Docker configurée")}</p>}
      {cfg.override&&!change&&<label className="consent"><input type="checkbox" checked={reset} onChange={e=>restore(e.target.checked)}/>{t("Rétablir la clé Docker")}</label>}
      <label className="modelpick">{t("Sélection du modèle")}
        <select value={mode} onChange={e=>selectMode(e.target.value)} aria-label={t("Sélection du modèle")}>
          <option value="auto">{t("Automatique · modèles gratuits")}</option>
          <option value="free">{t("Choisir un modèle gratuit")}</option>
          <option value="paid">{t("Choisir un modèle payant")}</option>
        </select>
      </label>
      {mode==="auto"?<p>{t("openrouter/free · sélection automatique parmi les modèles gratuits.")}</p>:<>
        {mode==="paid"&&<label className="modelpick"><input placeholder={t("Rechercher un modèle")} aria-label={t("Rechercher un modèle")} value={query} onChange={e=>setQuery(e.target.value)}/></label>}
        <label className="modelpick routerpick">{t("Modèle OpenRouter")}
          <select aria-label={t("Modèle OpenRouter")} value={choice} onChange={e=>{setChoice(e.target.value);approve(false)}}>
            <option disabled value="">{t("Choisir un modèle")}</option>
            {choice&&!selected&&<option disabled value={choice}>{choice}</option>}
            {options.map(m=><option key={m.id}>{m.id}</option>)}
          </select>
        </label>
        {!catalog?<p>{t("Chargement du catalogue…")}</p>:catalog.error?<button type="button" className="testlink" onClick={()=>retry(rev+1)}>{t("Catalogue indisponible · Réessayer")}</button>:
        choice&&!selected?<div><p className="amber">{t("Modèle actuel absent du catalogue compatible.")}</p>
          <button type="button" className="testlink" onClick={()=>selectMode("auto")}>{t("Passer à la sélection gratuite automatique")} <ArrowRight size={14}/></button></div>:
        <p>{t("Modèles compatibles avec les réponses structurées. Secours gratuit en cas d’échec.")}</p>}
        {mode==="paid"&&selected&&<p className="price">{t("USD / 1 M tokens ·")} {fmt(+selected.input*1e6,3)} {t("en entrée ·")} {fmt(+selected.output*1e6,3)} {t("en sortie")}</p>}
        {mode==="paid"&&<label className="modelpick">{language==="en"?"Maximum paid calls per UTC day":"Plafond d’appels payants par jour UTC"}
          <input type="number" min="1" max="100000" required step="1" value={cap} onChange={e=>{setCap(e.target.value);approve(false)}}/>
          <p>{language==="en"?"Shared by all sessions and paid models. Failed attempts count. This is not a spending limit.":"Partagé entre toutes les sessions et tous les modèles payants. Les échecs comptent. Le coût dépend du nombre de jetons."}</p>
        </label>}
        {requiresConsent&&<label className="consent amber"><input type="checkbox" checked={confirm} onChange={e=>approve(e.target.checked)}/>{t("J’autorise les appels facturés pour ce modèle.")}</label>}
      </>}
      {error&&<p className="amber" role="alert">{error}</p>}
    </fieldset>
    <footer><span>{mode==="paid"&&cfg.paid?(state.news.paid_calls??0)+(language==="en"?" paid calls today":" appels payants aujourd’hui"):mode!=="paid"&&quota&&quota.used+" / "+quota.limit+t(" appels · UTC")}</span>
      <button className="primary" disabled={!dirty||busy||!model||!cfg.writable||(requiresConsent&&!confirm)}><Check size={16}/>{t("Enregistrer")}</button>
    </footer>
  </form>
}

function GeneralSettings({state}){
  const [theme,choose]=useState(()=>localStorage.getItem("ct-theme") || themePreference);
  const [lang,setLang]=useState(language);
  return <div className="generalgrid">
    <section className="card padded preferences">
      <h2>{t("Préférences")}</h2>
      <p>{t("Ces réglages sont propres à ce navigateur.")}</p>
      <label className="modelpick">{t("Langue")}
        <select aria-label={t("Langue")} value={lang} onChange={e=>{
          setLang(e.target.value);
          localStorage.setItem("ct-language",e.target.value);

          location.reload();
        }}><option value="fr">Français</option><option value="en">English</option></select>
      </label>
      <label className="modelpick">{t("Thème")}
        <select aria-label={t("Thème")} value={theme} onChange={e=>{
          choose(e.target.value);applyTheme(e.target.value);localStorage.setItem("ct-theme",e.target.value);
        }}><option value="dark">{t("Sombre")}</option><option value="light">{t("Clair")}</option><option value="system">{t("Système")}</option></select>
      </label>
    </section>
    <section className="card padded preferences">
      <h2>{enUI ? "About CrypTrading" : "À propos de CrypTrading"}</h2>
      <div className="statline">Version <b>CrypTrading · {state.version}</b></div>
      <div className="statline">{t("Fuseau horaire")} <b>Europe/Paris</b></div>
      <button className="primary" onClick={async()=>{await api("logout",{},state.token);location.reload()}}>{t("Se déconnecter")}</button>
      <a href="#documentation/parametres"><BookOpen size={16}/>{enUI?"Settings guide":"Guide des paramètres"}</a>
    </section>
  </div>
}

function InferenceSettings({state,submit,busy,refresh,notify}) {
  const r = state.relay, quota = state.news.quota;
  const [paid,setPaid]=useState(!!state.router?.paid);
  useEffect(()=>setPaid(!!state.router?.paid),[state.router?.paid]);
  const {lan,tail,model,enabled}=r;
  const [form,setForm]=useState({lan,tail,model,enabled});
  const [checks,setChecks]=useState(null), [testing,setTesting]=useState(false), [error,setError]=useState("");
  const changed=form.lan!==lan || form.tail!==tail;
  const dirty=changed || form.model!==model || form.enabled!==enabled;
  const names=checks ? Object.values(checks).find(list=>list?.length) || [] : changed ? [] : r.models;
  function update(field,value) {
    if(field==="lan" || field==="tail") setChecks(null);
    setForm(f=>({...f,[field]:value}));
    setError("");
  }
  async function test() {
    setTesting(true);setError("");setChecks(null);
    try {
      const result=await api("ollama/test",{lan:form.lan,tail:form.tail},state.token);
      setChecks(result);
      const models=Object.values(result).find(list=>list?.length);
      if(!models) setError(t("Aucun modèle local disponible. Vérifie les adresses et le serveur Ollama."));
      else if(!models.includes(form.model)) update("model",models[0]);
    } catch(e) {setError(e.message)}
    finally {setTesting(false)}
  }
  return <div className="settingsgrid">
    <div className="stack aiforms">
    <form className="card setup" onSubmit={e=>{e.preventDefault();submit("ollama",form)}}>
      <div className="setuphead">
        <div className="setupicon"><Cpu size={21}/></div>
        <div className="flex"><h2>Ollama</h2><p>{form.enabled?t("Analyse locale sans quota"):state.router?.paid?t("OpenRouter seul · modèle payant"):t("Seul OpenRouter gratuit sera utilisé.")}</p></div>
        <button type="button" className="ctswitch" role="switch" aria-label={t("Utiliser Ollama")} aria-checked={form.enabled}
          onClick={()=>update("enabled",!form.enabled)}><span/></button>
      </div>
      {form.enabled && <fieldset disabled={testing || busy}>
        <div className="row"><h3>{t("Connexion directe")}</h3>
          <button type="button" className="testlink" onClick={test}><RefreshCw size={14}/>{testing?t("Test en cours…"):t("Tester la connexion")}</button>
        </div>
        <div className="formrow">
          {[["lan",t("Réseau local"),Monitor],["tail","Tailscale",Network]].map(([key,title,Icon])=>{
            const value=form[key], result=checks?.[value];
            return <label key={key}><Icon size={15}/>{title}
              <div><input aria-label={title} autoComplete="off" placeholder={key==="tail"?"inference.example.ts.net":"inference.lan"} value={value}
                onChange={e=>update(key,e.target.value.trim())}/><span>11434</span></div>
              {value && checks && <small className={result?.length?"green":"amber"}>{result===null?t("Injoignable"):result?.length+t(" modèles détectés")}</small>}
            </label>
          })}
        </div>
        <p>{t("Adresse IPv4 ou nom d’hôte. Le réseau local est prioritaire, puis Tailscale.")}</p>
        <label className="modelpick">{t("Modèle local")}
          <select aria-label={t("Modèle local")} value={form.model} disabled={!names.length} onChange={e=>update("model",e.target.value)}>
            {!names.includes(form.model) && <option disabled value={form.model}>{changed?t("Teste la connexion"):form.model}</option>}
            {names.map(name=><option key={name}>{name}</option>)}
          </select>
        </label>
        {error && <p role="alert" className="amber">{error}</p>}
      </fieldset>}
      <footer>
        <span aria-live="polite">{dirty?t("Modifications en attente"):r.busy?t("Analyse en cours"):t("Paramètres enregistrés")}</span>
        {dirty && <button type="button" disabled={testing || busy} onClick={()=>{setForm({lan,tail,model,enabled});setChecks(null);setError("")}}>{t("Annuler")}</button>}
        <button className="primary" disabled={!dirty || testing || busy || r.busy || (form.enabled && changed && !names.includes(form.model))}><Check size={16}/>{t("Enregistrer")}</button>
      </footer>
    </form>
    {state.router&&<RouterSettings key={state.router.model} onPaid={setPaid} state={state} refresh={refresh} notify={notify}/>}
    </div>
    <div className="settingsaside">
      <section className="card padded">
        <div className="row"><h2>{t("État du service")}</h2><Radio size={18} className={r.preferred?"green":"amber"}/></div>
        <div className="liveengine"><i className={r.preferred?"":"off"}/>{r.preferred?"Ollama":state.router?.paid?t("OpenRouter payant"):t("OpenRouter gratuit")}</div>
        <p>{r.preferred?r.model:state.router?.model}</p>
        {r.enabled&&!r.preferred&&<p className="amber">{r.connected?t("Modèle indisponible"):t("Serveur local indisponible")}</p>}
        <div className="statline">{t("Connexion")} <b>{r.connected?r.host===tail?"Tailscale":t("Réseau local"):"—"}</b></div>
        <div className="statline">{t("Dernière analyse locale")} <b>{r.last_ok?stamp(r.last_ok):"—"}</b></div>
        {r.last_error>(r.last_ok||0) && <p className="amber">{t("Dernier essai local en échec ·")} {stamp(r.last_error)}</p>}
      </section>
      {!paid && quota && <section className="card padded">
        <div className="row"><h2>{t("Quota OpenRouter")}</h2><Clock3 size={16}/></div>
        <p>{t("Partagé entre toutes les sessions.")}</p>
        {quota && <><div className="quotafigure"><strong>{quota.used}</strong> / {quota.limit} {t("appels aujourd’hui")}</div>
          <progress aria-label={t("Quota OpenRouter utilisé")} value={quota.used} max={quota.limit}/>
          <p>{t("Réinitialisation à minuit UTC")}</p></>}
      </section>}
    </div>
  </div>
}

function SymbolPicker({currency,selected,change,catalog,refresh,covered}){
  const [query,search]=useState("");
  const en=language==="en",options=catalog?.[currency]||[];
  const available=options.filter(x=>x.includes(query.trim().toUpperCase())&&!selected.includes(x));
  const uncovered=selected.filter(x=>!covered.includes(x));
  return <div className="symbolpicker">
    <div className="row"><strong>{en?"Selected assets":"Cryptos sélectionnées"} · {selected.length}/24</strong>
    <button type="button" disabled={!selected.length} onClick={()=>change([])}>{en?"Clear":"Tout retirer"}</button></div>
    <div className="assets">{selected.map(x=><button type="button" key={x} aria-label={(en?"Remove ":"Retirer ")+x} onClick={()=>change(selected.filter(y=>y!==x))}>{x}<X size={13}/></button>)}</div>
    <input type="search" aria-label={en?"Search assets":"Rechercher une crypto"} placeholder={en?"Search a symbol…":"Rechercher un symbole…"} value={query} onChange={e=>search(e.target.value)} onKeyDown={e=>{if(e.key==="Enter")e.preventDefault()}}/>
    {!catalog?<p>{t("Chargement…")}</p>:catalog.error?<button type="button" onClick={refresh}>{catalog.error} · {t("Réessayer")}</button>:
    <div className="tickerlist">{available.map(x=><button key={x} type="button" disabled={selected.length>=24} onClick={()=>{change([...selected,x]);search("")}}><Plus size={12}/>{x}</button>)}{!available.length&&<p>{en?"No other results":"Aucun autre résultat"}</p>}</div>}
    <p>{options.length} {en?"Kraken spot markets":"marchés Kraken au comptant"} · {currency}. {en?"Price history is checked at creation.":"L’historique est vérifié à la création."}</p>
    {!!uncovered.length&&<p className="amber">{en?"Market-wide news only":"Actualités générales uniquement"} · {uncovered.join(", ")}</p>}
    {selected.length===1&&<p>{en?"Training also uses":"L’entraînement utilise aussi"} {selected[0]==="BTC"?"ETH":"BTC"}/{currency} {en?"without trading it.":"sans l’inclure dans les achats."}</p>}
  </div>
}

const enUI=language==="en";
const unlimited=enUI?"No end date":"Sans échéance";
const dateTime=ts=>when(ts,{day:"2-digit",month:"short",year:"numeric",hour:"2-digit",minute:"2-digit"});
function durationText(seconds){
  if(!seconds)return unlimited;
  const days=Math.floor(seconds/86400),hours=Math.floor(seconds%86400/3600),mins=Math.floor(seconds%3600/60);
  return [days&&days+(enUI?" d":" j"),hours&&hours+" h",mins&&mins+" min"].filter(Boolean).join(" ");
}

function DurationFields({value,change,automatic=false}){
  const {unit,count}=value;
  return <div className="durationfields">
    {unit!==0&&<input type="number" aria-label={enUI?"Total duration":"Durée totale"} min="1" step="1" max={87600/unit} required
      value={count} onChange={e=>change({...value,count:e.target.value})}/>}
    <select aria-label={enUI?"Duration unit":"Unité de durée"} value={unit}
      onChange={e=>change({unit:+e.target.value,count:count||30})}>
      {!automatic&&<option value={0}>{unlimited}</option>}
      <option value={24}>{enUI?"Days":"Jours"}</option>
      <option value={1}>{enUI?"Hours":"Heures"}</option>
    </select>
  </div>
}

function Schedule({state,submit,busy}){
  const {start,end,seconds,expired}=state.timing;
  const automatic=!!state.campaign;
  const [editing,edit]=useState(false);
  const initial=seconds&&seconds%86400?
    {unit:1,count:Math.ceil(seconds/3600)}:{unit:24,count:seconds?seconds/86400:30};
  const [value,change]=useState(initial);
  const hours=value.unit?Number(value.count)*value.unit:null;
  const next=hours&&start?start+hours*3600:null;
  const past=next!==null&&next<=state.now;
  const closed=automatic&&expired;
  return <section className="card padded schedule">
    <div className="row"><Clock3 size={18}/><h2>{enUI?"Session duration":"Durée de la session"}</h2></div>
    <div className="durationvalue">{durationText(seconds)}</div>
    <p>{start?(enUI?"Started on ":"Début le ")+dateTime(start):(enUI?"Starts on first launch":"À compter du premier démarrage")}</p>
    {end&&<p>{expired?t("Fin"):t("Fin prévue")} · {dateTime(state.campaign?.until??end)}</p>}
    {closed?<p>{t("Suivi terminé")}</p>:editing?
      <form onSubmit={e=>{e.preventDefault();submit("sessions/duration",{key:state.key,hours,previous_end:end})}}>
        <DurationFields value={value} change={change} automatic={automatic}/>
        <p>{enUI?"Total time since first start, including pauses.":"Durée totale depuis le premier démarrage, pauses comprises."}</p>
        {next&&next!==end&&<p className={past?"amber":"green"}>{past?(enUI?"Choose a future end time.":"Choisis une échéance future."):(enUI?"New end date · ":"Nouvelle fin · ")+dateTime(next)}</p>}
        {state.key==="phase5/croisement"&&state.multi_available&&<p className="amber">{enUI?"Ending this campaign stops the shared news collector.":"La fin de cette campagne arrête la collecte d’actualités partagée avec Multicrypto."}</p>}
        <div className="row"><button type="button" disabled={busy} onClick={()=>{change(initial);edit(false)}}>{t("Annuler")}</button>
          <button className="primary" disabled={busy||past||(hours===null?seconds===null:hours*3600===seconds)}>{t("Enregistrer")}</button>
        </div>
      </form>:<button className="editduration" onClick={()=>edit(true)}><Pencil size={14}/>{enUI?"Change duration":"Modifier la durée"}</button>}
    {!closed&&<p>{enUI?"Tracking ends without selling positions.":"À l’échéance, le suivi s’arrête sans vendre les positions."} {automatic?(enUI?"This ends the campaign permanently.":"La clôture de la campagne est définitive."):expired?(enUI?"Extend before restarting.":"Prolonge la durée pour pouvoir redémarrer."):""}</p>}
  </section>
}

function CurrentSession({state,busy,submit,stop}){
  return <div className="currentgrid">
    <section className="card padded currentinfo">
      <SessionSummary data={state} current/>
    </section>
    <div className="stack">
      <Schedule state={state} key={state.key+":"+state.timing.seconds} busy={busy} submit={submit}/>
      {state.key && (state.managed===state.key || (state.campaign && !state.campaign.finished)) &&
            <section className="card padded endtracking">
              <h3>{t("Suivi de la session sélectionnée")}</h3>
              <p>{t("Suspendre les achats conserve les ventes et les stops. L’arrêt coupe la surveillance sans vendre les positions.")}</p>
              <p>{state.campaign?t("L’arrêt de cette campagne est définitif."):t("Tu pourras relancer cette session avec Démarrer.")}</p>
              {state.key==="phase5/croisement" && state.multi_available && <p>{t("Cette campagne alimente aussi les actualités Multicrypto. Sans autre collecte, les achats Actualités et Complet seront bloqués après expiration du filtre.")}</p>}
              <button type="button" disabled={busy} onClick={stop}><Square size={15}/>{t("Arrêter le suivi")}</button>
            </section>}
    </div>
  </div>
}

function Risk({ copy, state, submit, busy, mode, setMode, progress }) {
  const [duration,changeDuration]=useState(copy&&state.timing.seconds?{unit:1,count:Math.ceil(state.timing.seconds/3600)}:{unit:0,count:30});
  const [currency,setCurrency]=useState(state.currency||"EUR");
  const [symbols,selectSymbols]=useState(copy?state.pairs.map(p=>p.split("/")[0]):[]);
  const [revision,retry]=useState(0),catalog=useRead("markets",revision);
  const money=formatMoney(currency);
  const en=language==="en";
  const valid=mode==="duo" || (symbols.length>0&&symbols.every(x=>catalog?.[currency]?.includes(x)));
  const [cfg, set] = useState({ ...state.settings }),
    [name, setName] = useState(copy?((en?"Copy of ":"Copie de ")+sessionName(state,state.key)).slice(0,64):""),
    [provider, setProvider] = useState(copy?state.provider:state.default_provider || "ollama"),
    [strategy, setStrategy] = useState(state.key.split("/")[1] || "croisement");
  const risk = Object.fromEntries(fields.map(([k]) => [k, +cfg[k]]));
  const choose = (profile) => {
    const [trade_pct, exposure_pct, daily_pct, drawdown_pct] =
      state.profiles[profile];
    set({
      ...cfg,
      profile,
      trade_pct,
      exposure_pct,
      daily_pct,
      drawdown_pct,
      total_risk_pct: 2 * trade_pct,
    });
  };
  return (
    <form
      className="riskgrid"
      onSubmit={(e) => {
        e.preventDefault();
        submit("sessions", {
          mode,currency,hours:duration.unit?duration.unit*Number(duration.count):null,symbols:mode==="multi"?symbols:undefined,
          name,
          strategy,
          provider,
          risk: { profile: cfg.profile, ...risk },
        });
      }}
    >
      <section className="card padded">
        <h2>{t("Nouvelle session de simulation")}</h2>
        <a href="#documentation/risque"><BookOpen size={16}/>{t("Comprendre les limites")}</a>
        <label>{t("Mode de simulation")}
          <select aria-label={t("Mode de simulation")} value={mode} onChange={e => {history.replaceState(null,"","#parametres/new/"+e.target.value); setMode(e.target.value)}}>
            <option value="duo">{t("BTC + ETH · 2 actifs")}</option>
            <option value="multi">{en?"Multicrypto · 1 to 24 assets":"Multicrypto · 1 à 24 actifs"}</option>
          </select>
        </label>
        <label>{en?"Quote currency":"Devise de la session"}
          <select aria-label={en?"Quote currency":"Devise de la session"} value={currency} onChange={e=>{setCurrency(e.target.value);selectSymbols([])}}>
            <option value="EUR">EUR · Euro (€)</option><option value="USD">USD · Dollar ($)</option>
          </select>
        </label>
        {mode==="multi"?<SymbolPicker key={currency} selected={symbols} change={selectSymbols} currency={currency} catalog={catalog} refresh={()=>retry(revision+1)} covered={state.news.symbols?.length?state.news.symbols:["BTC","ETH"]}/>:<p>BTC/{currency} · ETH/{currency}</p>}
        <p>{en?"Amounts use this currency without conversion.":"Les montants saisis utilisent cette devise, sans conversion."}</p>
        <p>
          {t("Chaque portefeuille partira du même capital. La session actuelle et son historique resteront inchangés.")}
        </p>
        <div className="formrow">
          <label>
            {t("Nom de session")}
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t("Ex. Test prudent")}
              maxLength={64}
              pattern="[^\/\\]*"
              title={t("64 caractères maximum, sans barre oblique")}
            />
          </label>
          <label>
            {t("Stratégie")}
            <select
              value={strategy}
              onChange={(e) => setStrategy(e.target.value)}
            >
              <option value="croisement">{t("Croisement")}</option>
              <option value="cassure">{t("Cassure")}</option>
            </select>
          </label>
        </div>
        {state.providers && !state.relay && (
          <>
            <h3>{t("Analyse des actualités")}</h3>
            <div className="formrow">
              <label>
                {t("Fournisseur IA")}
                <select
                  value={provider}
                  onChange={(e) => setProvider(e.target.value)}
                >
                  {Object.keys(state.providers).map((k) => (
                    <option key={k} value={k}>
                      {label(k)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                {t("Modèle")}
                <input value={(provider === "openrouter" && state.router?.model) || state.providers[provider] || ""} readOnly />
              </label>
            </div>
            <p
              className={
                provider !== "ollama" && !state[provider + "_configured"] ? "amber" : ""
              }
            >
              {provider === "openrouter"
                ? state.openrouter_configured
                  ? state.router?.paid ? (enUI ? "Paid model · daily call limit " : "Modèle payant · plafond quotidien de ") + state.router.paid_limit : t("Titres publics transmis à OpenRouter par lots. Modèles gratuits uniquement, avec openrouter/free en secours.")
                  : t("Clé OpenRouter absente du serveur.")
                : provider === "openai"
                ? state.openai_configured
                  ? t("Les titres publics seront transmis à OpenAI. Les appels API peuvent être facturés.")
                  : t("Clé OpenAI absente. Configurez-la sur le serveur pour activer ce choix.")
                : t("Les titres publics sont analysés localement par Ollama.")}
            </p>
          </>
        )}
        <h3>{enUI?"Session duration":"Durée de la session"}</h3>
        <DurationFields value={duration} change={changeDuration}/>
        <p>{enUI?"Starts on first launch. Pauses count towards the duration.":"La durée commence au premier démarrage et inclut les pauses."}</p>
        <h3>{t("Profil de départ")}</h3>
        <div className="profiles">
          {Object.entries(state.profiles).map(([k, v]) => (
            <button
              type="button"
              onClick={() => choose(k)}
              aria-pressed={cfg.profile === k}
              key={k}
            >
              <Shield size={18} />
              {label(k)}
              <span>{fmt(v[0])} {t("% par achat")}</span>
            </button>
          ))}
        </div>
        <h3>{t("Limites personnalisées")}</h3>
        <div className="formrow">
          {fields.map(([k, t, u]) => (
            <label key={k}>
              {t}
              <div>
                <input
                  required
                  type="number"
                  step="any"
                  min="0.000001"
                  max={u === "€" ? 1e9 : k === "stop_pct" ? 99.999999 : 100}
                  value={cfg[k]}
                  onChange={(e) => set({ ...cfg, [k]: e.target.value })}
                />
                <span>{u==="€"?symbolFor(currency):u}</span>
              </div>
            </label>
          ))}
        </div>
        <button
          className="primary create"
          disabled={busy || !valid || (provider !== "ollama" && !state[provider + "_configured"])}
        >
          <Plus size={17} />
          {progress||t("Créer la session")}
        </button>
      </section>
      <div className="stack">
        <section className="card padded">
          <div className="walletname">
            <Tile icon={ShieldCheck} tint="#3ce0b4" />
            <h2>{t("Budget de risque")}</h2>
          </div>
          <div className="estimate">
            {money((risk.capital * risk.trade_pct) / 100,2)}
          </div>
          <span className="caption">{t("Perte visée par achat")}</span>
          {[
            [t("Capital par portefeuille"), risk.capital],
            [
              t("Exposition maximale"),
              Math.min((risk.capital * risk.exposure_pct) / 100, risk.max_eur),
            ],
            [t("Pause journalière"), (risk.capital * risk.daily_pct) / 100],
            [t("Suspension sur recul"), (risk.capital * risk.drawdown_pct) / 100],
          ].map(([k, v]) => (
            <div className="kv" key={k}>
              {k}
              <b>{money(v,2)}</b>
            </div>
          ))}
          <p>
            {t("Estimations au capital initial. Les seuils de suspension ne garantissent pas la perte maximale.")}
          </p>
        </section>
      </div>
    </form>
  );
}
function Modal({ close, children }) {
  const headingId = useId();
  const ref = useRef(null);
  useEffect(() => {
    const dialog = ref.current;
    const heading = dialog.querySelector("h1,h2,h3");
    if (heading) {
      heading.id ||= headingId;
      dialog.setAttribute("aria-labelledby", heading.id);
    }
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="dialogbody">
        <button aria-label={t("Fermer")} className="close" onClick={close}>
          <X size={20} />
        </button>
        {children}
      </div>
    </dialog>
  );
}
function Campaign({ state, open }) {
  const c = state.campaign;
  const days=Math.ceil((c.end-c.start)/86400);
  const elapsed = Math.max(0, Math.min(state.now, c.until) - c.start);
  const progress = elapsed / (c.end - c.start);
  const alert =
    !c.finished && (c.issues.length || c.state === "Supervision interrompue");
  return (
    <section className="card campaign">
      <div>
        <strong>
          {c.pairs && state.pairs.length + t(" paires · ")}{t("Jour")} {Math.min(days, 1 + Math.floor(elapsed / 86400))} {enUI?"of":"sur"} {days}
        </strong>
        <div className="meter">
          <div style={{ width: 100 * progress + "%" }} />
        </div>
      </div>
      <div>
        <strong className={alert ? "amber" : c.finished ? "" : "green"}>
          {t(c.state)}
        </strong>
        <span className="caption">
          {c.finished ? t("Fin") : t("Fin prévue")} {t("le")} {stamp(c.until)}
        </span>
      </div>
      <div>
        <strong>
          {alert ? c.issues[0] || t("Contrôle en retard") : t("Dernier contrôle")}
        </strong>
        <span className="caption">{stamp(c.checked)}</span>
      </div>
      <button className="campaignlink" onClick={open}>
        <ScrollText size={16} /> {t("Bilans et incidents")} <ChevronRight size={14} />
      </button>
    </section>
  );
}

function Reports({ state }) {
  const c = state.campaign;
  return (
    <>
      <h2>{enUI?"Tracking":"Suivi"} · {durationText(c.end-c.start)}</h2>
      <p>
        {t("Du")} {stamp(c.start)} {t("au")} {stamp(c.until)}{t(", heure de Paris. Les bilans suivent les journées UTC du moteur de risque.")}
      </p>
      {!c.finished &&
        c.issues.map((x) => (
          <p className="amber" key={x}>
            {x}
          </p>
        ))}
      <h3>{t("Bilans quotidiens")}</h3>
      {!c.reports.length && <p>{t("Premier bilan en préparation.")}</p>}
      {c.reports.map((name) => (
        <a
          key={name}
          className="sessionitem reportlink"
          target="_blank"
          rel="noopener noreferrer"
          href={"/api/report?" + new URLSearchParams({ key: state.key, name, lang: language })}
        >
          {name === "final"
            ? t("Bilan final")
            : name +
              (!c.finished &&
              name === new Date(state.now * 1000).toISOString().slice(0, 10)
                ? t(" · provisoire")
                : "")}
          <ExternalLink size={15} />
        </a>
      ))}
      <h3 className="incidenttitle">{t("Derniers incidents et reprises")}</h3>
      {!c.events.length && <p>{t("Aucun incident enregistré.")}</p>}
      {c.events.map(([ts, detail], i) => (
        <p key={i}>
          <span className="caption">{stamp(ts)}</span>
          <br />
          {detail}
        </p>
      ))}
    </>
  );
}

const sessionStorageKey = "cryptrading.session";
function savedSession() {
  const link = new URLSearchParams(location.search).get("session");
  if (link) return link;
  try {
    return sessionStorage.getItem(sessionStorageKey) || "";
  } catch {
    return "";
  }
}

function preferredPair(state) {
  const available = state.pairs || pairs;
  try {
    const saved = sessionStorage.getItem(sessionStorageKey + ".pair." + state.key);
    if (available.includes(saved)) return saved;
  } catch {
    // Stockage désactivé.
  }
  return available.includes("SOL/EUR") ? "SOL/EUR" : available[0];
}

function SessionSummary({data,current=false}){
  const sessionKey=data.key,en=language==="en";
  return (
    <div className="sessiondetails">
      {current?<h2>{sessionName(data,sessionKey)}</h2>:<h3>{sessionName(data,sessionKey)}</h3>}
      <p>{modes[data.mode]} · {label(sessionKey.split("/")[1])} · {data.pairs[0].split("/")[1]}</p>
      {!current&&<div className="kv">{data.timing.expired?t("Fin"):t("Fin prévue")}<b>{data.timing.end?dateTime(data.campaign?.until??data.timing.end):data.timing.seconds?durationText(data.timing.seconds):unlimited}</b></div>}
      <div className="assets">{data.pairs.map(pair=><span key={pair}>{pair}</span>)}</div>
      {current&&<h3>{enUI?"Risk limits":"Limites de risque"}</h3>}
      <div className="kv">{t("Profil")}<b>{label(data.settings.profile)}</b></div>
      {fields.map(([key,title,unit])=><div key={key} className="kv">{title}<b>{fmt(data.settings[key])} {unit==="€"?symbolFor(data.currency):unit}</b></div>)}
      <h3>{en?"Execution assumptions":"Hypothèses d’exécution"}</h3>
      {[[t("Frais"),"fee_pct"],[en?"Slippage":"Glissement","slippage_pct"],[en?"Maximum spread":"Écart maximal","max_spread_pct"]].map(([title,k])=><div key={k} className="kv">{title}<b>{fmt(data.settings[k])} %</b></div>)}
      <div className="kv">{en?"Maximum quote age":"Âge maximal du cours"}<b>{data.settings.max_age_seconds} s</b></div>
      <div className="kv">{en?"Minimum margin":"Marge minimale"}<b>{fmt(data.margin)} %</b></div>
      <div className="kv">{t("Analyse IA")}<b>{providerTitle(data)}</b></div>
      {data.news.symbols?.length>0 && data.pairs.some(x=>!data.news.symbols.includes(x.split("/")[0]))&&<p className="amber">{en?"Market-wide news only":"Actualités générales uniquement"} · {data.pairs.filter(x=>!data.news.symbols.includes(x.split("/")[0])).join(", ")}</p>}
      <p>{en?"The original limits and markets are fixed. Create another session to change them.":"Les limites et les marchés sont fixés à la création. Pour les modifier, crée une autre session."}</p>
    </div>
  );
}

function Impact({state}){
  const data=useRead("impact?key="+encodeURIComponent(state.key),Math.floor(state.now/60));
  const amount=formatMoney(state.currency);
  const items=counts=>Object.entries(counts).map(([reason,n])=><div key={reason} className="kv">{label(reason)}<b>{n}</b></div>);
  return <section className="card padded impact">
    <h2>{enUI?"Purchase decisions":"Décisions d’achat"}</h2>
    <p>{enUI?"All markets since session start. Expand a portfolio for details.":"Tous les marchés depuis le début de la session. Ouvre un portefeuille pour voir les motifs."}</p>
    {!data||data.error?<p>{data?.error||t("Chargement…")}</p>:data.map(row=>
      <details key={row.name}>
        <summary>{label(row.name)} · {row.reasons["achat transmis"]||0} {enUI?"submitted":"transmis"} · {row.vetoes} {enUI?"filtered":"filtrés"}</summary>
        {items(row.reasons)}
        {!Object.keys(row.reasons).length&&<p>{enUI?"No hourly decision yet.":"Aucune décision horaire pour le moment."}</p>}
        {!!Object.keys(row.refusals).length&&<><h3>{enUI?"Execution rejections, all orders":"Refus à l’exécution, tous ordres"}</h3>{items(row.refusals)}</>}
        {row.vetoes>0&&<>
          <h3>{enUI?"Closed reference trades":"Opérations clôturées par la référence"} · {row.matched}/{row.vetoes}</h3>
          {row.matched>0&&<><div className="kv">{enUI?"Losses avoided":"Pertes évitées"}<b>{amount(row.avoided,2)}</b></div>
          <div className="kv">{enUI?"Gains missed":"Gains manqués"}<b>{amount(row.missed,2)}</b></div></>}
          <p>{enUI?"Same pair and hour, net of fees, at reference size. These amounts are estimates.":"Même paire et même heure, frais déduits, avec les montants de la référence. Ces estimations ne mesurent pas la performance réelle du filtre."}</p>
        </>}
      </details>)}
  </section>
}

const channels={telegram:"Telegram",discord:"Discord",ntfy:"ntfy",gotify:"Gotify"};
function Notifications({state,notify}){
  const data=useRead("notifications");
  const [savedState,update]=useState(null), [draft,set]=useState(null), [busy,wait]=useState(false),[editing,edit]=useState(false);
  const [error,fail]=useState("");
  if(!data||!data.options)return <Empty>{data?.error||t("Chargement…")}</Empty>;
  const current=savedState||data, form=draft||current, {channel,trades,incidents,reports}=form;
  const stored=form.options.includes(channel), showFields=channel&&(!stored||editing);
  const fields={
    telegram:[["token",enUI?"Bot token":"Jeton du bot","123456:…"],["chat_id",enUI?"Chat ID":"Identifiant du chat","-100…"]],
    discord:[["url","Webhook Discord","https://discord.com/api/webhooks/…"]],
    ntfy:[["url",enUI?"Topic URL":"Adresse du sujet","https://ntfy.example.org/topic"],["token",enUI?"Token (optional)":"Jeton (facultatif)",""]],
    gotify:[["url",enUI?"Message URL":"Adresse d’envoi","https://gotify.example.org/message"],["token",enUI?"Application token":"Jeton de l’application",""]]
  };
  async function save(e,remove=false){
    e.preventDefault();
    if(remove&&!window.confirm((enUI?"Delete saved credentials for ":"Supprimer les identifiants enregistrés pour ")+channels[channel]+" ?"))return;
    const body=remove?{channel:form.channel===current.channel?"":current.channel,remove:channel,trades:current.trades,incidents:current.incidents,reports:current.reports}:{channel,trades,incidents,reports};
    if(showFields&&!remove)body.destination=Object.fromEntries(new FormData(e.currentTarget));
    wait(true);fail("");
    try{
      const saved=await api("notifications",body,state.token);
      update(saved);
      set(saved);edit(false);
      notify(enUI?"Preferences saved":"Préférences enregistrées");
    }catch(error){fail(error.message)}
    finally{wait(false)}
  }
  return <form className="card padded notificationform" onSubmit={e=>save(e)}>
    <h2>Notifications</h2>
    <p>{enUI?"Choose one destination for all sessions.":"Choisis une destination commune à toutes les sessions."}</p>
    <label className="destination">Destination
      <select disabled={busy} value={channel} onChange={e=>{set({...form,channel:e.target.value});edit(false);fail("")}}>
        <option value="">{enUI?"Disabled":"Désactivées"}</option>
        {Object.entries(channels).map(([k,title])=><option key={k} value={k}>{title}{form.options.includes(k)?" ✓":""}</option>)}
      </select>
    </label>
    {stored&&<div className="destinationActions">
      <button type="button" disabled={busy} onClick={()=>edit(!editing)}>{editing?t("Annuler"):enUI?"Replace credentials":"Remplacer les identifiants"}</button>
      {!editing&&<button type="button" disabled={busy} onClick={e=>save(e,true)}><Trash2 size={15}/>{t("Supprimer")}</button>}
    </div>}
    {showFields&&<div className="destinationFields" key={channel}>
      {fields[channel].map(([key,title,hint])=><label key={key} className="destination">{title}
        <input name={key} type="password" autoComplete="new-password" spellCheck={false} placeholder={hint}
          maxLength={1024} required={channel!=="ntfy"||key!=="token"}/>
      </label>)}
      <p>{enUI?"Saved credentials stay on the server.":"Après enregistrement, les identifiants restent sur le serveur."} <a href="#documentation/notifications">{enUI?"Setup guide":"Guide de configuration"}</a></p>
    </div>}
    {channel&&<fieldset disabled={busy}>
      <legend>{enUI?"Events":"Événements"}</legend>
      {Object.entries({trades:enUI?"Simulated trades":"Achats et ventes simulés",incidents:enUI?"Campaign incidents":"Incidents des campagnes",reports:enUI?"Closed campaign reports":"Bilans clôturés des campagnes"}).map(([k,title])=>
        <label key={k}><input type="checkbox" checked={form[k]} onChange={e=>set({...form,[k]:e.target.checked})}/> {title}</label>)}
    </fieldset>}
    {error&&<p role="alert" className="amber">{error}</p>}
    {form.error&&channel===current.channel&&<p className="amber">{enUI?"Delivery failed. Check the destination.":"Échec d’envoi. Vérifie la destination."}</p>}
    <button disabled={busy||!!channel&&!trades&&!incidents&&!reports} className="primary">{t("Enregistrer")}</button>
  </form>
}

function SessionDetails({sessionKey,close,manage,archive,duplicate}) {
  const data=useRead("state?"+new URLSearchParams({key:sessionKey}));
  const en=language==="en";
  return <Modal close={close}>
    <h2>{en?"Session settings":"Paramètres de la session"}</h2>
    {!data || data.error ? <Empty>{data?.error||t("Chargement…")}</Empty> :
    <><SessionSummary data={data}/>
      <div className="sessiontools">
        <button onClick={duplicate}>{en?"Duplicate":"Dupliquer"}</button>
        {!data.active&&(!data.campaign||data.campaign.finished)&&<button onClick={archive}>{en?"Archive":"Archiver"}</button>}
        <button className="primary" onClick={manage}>{en?"Manage this session":"Gérer cette session"}</button></div>
    </>}
  </Modal>
}

function SessionManager({state,go,refresh,notify,manage,reload}) {
  async function archive(key,action){
    try{
      await api("command",{key,action},state.token);
      showDetails(null);
      await reload(action==="restore"?key:key===state.key?"":state.key,true);
    }catch(e){notify(e.message)}
  }
  const [inspect,showDetails]=useState(null);
  const [edit,setEdit]=useState(null), [name,setName]=useState(""),
    [pending,setPending]=useState(false), [error,setError]=useState("");
  async function rename(e) {
    e.preventDefault();
    setPending(true);
    setError("");
    try {
      await api("sessions/rename",{key:edit,name:name.trim()},state.token);
      await refresh();
      setEdit(null);
      notify(t("Session renommée"));
    } catch (e) {setError(e.message)}
    finally {setPending(false)}
  }
  return <div className="stack">
    <div className="helpbar"><a href="#documentation/sessions"><BookOpen size={16}/>{t("Guide des sessions")}</a></div>
    {state.freqtrade&&<section className="card"><Head title="Freqtrade" hint={"Kraken · "+t("Simulation indépendante")} action={t("Voir le suivi")} onClick={()=>go("services")}/></section>}
    {Object.entries(modes).map(([id,title])=><section className="card sessionlist" key={id}>
      <Head title={title} hint={(id==="duo"?2:"1–24")+(language==="en"?" assets":" actifs")} action={t("Nouvelle session")} onClick={()=>go("parametres",id)}/>
      {state.sessions.filter(k=>state.modes[k]===id).map(k=><div className="sessionrow" key={k}>
        <Layers size={17}/>
        <div className="sessioninfo"><strong>{sessionName(state,k)}</strong><small>{label(k.split("/")[1])} · {state.baskets?.[k]?.length} {language==="en"?"markets":"marchés"} · {state.baskets?.[k]?.[0]?.split("/")[1]} {t("· 5 portefeuilles")}</small></div>
        {state.key===k&&<Badge tone="green">{t("Sélectionnée")}</Badge>}
        <button className="inspectsession" aria-label={t("Paramètres")+" · "+title+" · "+sessionName(state,k)} onClick={()=>showDetails(k)}><Settings size={15}/>{t("Paramètres")}</button>
        <button className="renamebutton" aria-label={t("Renommer ")+title+" · "+sessionName(state,k)}
          onClick={()=>{setName(sessionName(state,k));setEdit(k);setError("")}}><Pencil size={14}/>{t("Renommer")}</button>
      </div>)}
      {!state.sessions.some(k=>state.modes[k]===id)&&<Empty>{t("Aucune session")}</Empty>}
    </section>)}
    {!!state.archived?.length&&<section className="card padded">
      <h2>Archives</h2>
      {state.archived.map(k=><div className="kv" key={k}>{modes[state.modes[k]]} · {sessionName(state,k)} · {label(k.split("/")[1])}
        <button onClick={()=>archive(k,"restore")}>{enUI?"Restore":"Restaurer"}</button></div>)}
    </section>}
    {inspect&&<SessionDetails archive={()=>archive(inspect,"archive")} duplicate={async()=>{
      if(await reload(inspect,true)) location.hash="parametres/new/"+state.modes[inspect]+"/copy";
    }} manage={()=>manage(inspect)} sessionKey={inspect} close={()=>showDetails(null)}/>}
    {edit&&<Modal close={()=>{if(!pending)setEdit(null)}}>
      <form className="renameform" onSubmit={rename}>
        <h2>{t("Renommer la session")}</h2>
        <p>{modes[state.modes[edit]]} · {label(edit.split("/")[1])}</p>
        <label>{t("Nom de la session")}<input required autoFocus maxLength={64} value={name} onFocus={e=>e.target.select()}
          onChange={e=>{setName(e.target.value);setError("")}} /></label>
        {error?<p role="alert" className="amber">{error}</p>:<p>{t("Le suivi, les liens et l’historique restent inchangés.")}</p>}
        <div className="dialogactions">
          <button type="button" disabled={pending} onClick={()=>setEdit(null)}>{t("Annuler")}</button>
          <button className="primary" disabled={pending||!name.trim()||name.trim()===sessionName(state,edit)}>{t("Enregistrer")}</button>
        </div>
      </form>
    </Modal>}
  </div>
}
function simulationStatus(state, offline) {
  if (offline) return ["offline", t("Simulation · Hors connexion")];
  if (state.timing?.expired || state.campaign?.finished)
    return ["finished", t("Simulation terminée")];
  if (!state.active) return ["stopped", t("Simulation arrêtée")];
  if (state.paused) return ["paused", t("Simulation · Achats suspendus")];

  const fresh = state.pairs.filter(pair => {
    const quote = state.quotes[pair];
    return quote && state.now - quote.timestamp <= +state.settings.max_age_seconds;
  }).length;
  if (fresh && fresh === state.pairs.length)
    return ["running", t("Simulation en cours")];
  if (fresh && state.mode === "multi")
    return ["partial", `Simulation · ${fresh}/${state.pairs.length} ${t("cours frais")}`];
  return ["waiting", t("Simulation · Connexion…")];
}

function Access(){
  const [access,set]=useState(null), [error,fail]=useState(""), [busy,wait]=useState(false);
  useEffect(()=>{api("auth").then(set).catch(()=>fail(t("Serveur local indisponible")))},[]);
  if(access?.authenticated)return <App/>;
  const setup=access?.setup;
  async function submit(e){
    e.preventDefault();
    const body=Object.fromEntries(new FormData(e.currentTarget));
    if(setup&&body.password!==body.repeat)return fail(t("Les mots de passe diffèrent."));
    wait(true);fail("");
    try{
      await api("auth",{code:body.code,password:body.password});
      set({authenticated:true});
    }catch(err){fail(err.message)}
    finally{wait(false)}
  }
  return <main className="access">
    <form onSubmit={submit}>
      <div className="accessbrand"><AtlasMark/>CrypTrading
        <button type="button" onClick={()=>{localStorage.setItem("ct-language",enUI?"fr":"en");location.reload()}}>{enUI?"Français":"English"}</button>
      </div>
      {access?<><h1>{setup?t("Créer le compte administrateur"):t("Connexion administrateur")}</h1>
        {setup&&<>
          <label>{t("Code d’installation")}<input type="password" autoComplete="one-time-code" name="code" required/></label>
          <details><summary>{t("Où trouver le code ?")}</summary><p>{t("Sur le serveur, depuis le dossier du projet, exécute cette commande.")}</p><code>docker compose exec dashboard cat data/setup-code</code></details>
        </>}
        <label>{setup?t("Mot de passe · 12 caractères minimum"):t("Mot de passe")}<input type="password" name="password" required minLength={12} maxLength={256} autoComplete={setup?"new-password":"current-password"}/></label>
        {setup&&<label>{t("Confirmer le mot de passe")}<input type="password" name="repeat" required autoComplete="new-password"/></label>}
        <button className="primary" disabled={busy}>{setup?t("Créer le compte"):t("Se connecter")}</button>
      </>:error?<button type="button" onClick={()=>location.reload()}>{t("Réessayer")}</button>:t("Chargement…")}
      {error&&<p role="alert">{error}</p>}
    </form>
  </main>
}

function Backups({state,load,notify}){
  const [revision,refresh]=useState(0),[busy,wait]=useState(false),[error,fail]=useState("");
  const q=new URLSearchParams({key:state.key});
  const data=useRead("backups?"+q,revision);
  if(!data||data.error)return <Empty>{data?.error||t("Chargement…")}</Empty>;
  async function submit(path,body={}){
    wait(true);fail("");
    try{
      const result=await api("backups"+path,body,state.token);
      if(result.key)await load(result.key,true);
      else refresh(x=>x+1);
      notify(result.key?t("Copie créée, suivi arrêté."):t("Enregistrement effectué."));
    }catch(e){fail(e.message)}
    finally{wait(false)}
  }
  const restore=(from,file)=>{
    if(confirm(t("Créer une copie à l’arrêt avec les achats suspendus ?")))submit("/restore"+from,file);
  };
  return <div className="generalgrid backups">
    <section className="card padded">
      <h2>{state.key?sessionName(state,state.key):t("Aucune session")}</h2>
      {state.key&&<>
        <div className="sessiontools">
          <button disabled={busy} className="primary" onClick={()=>submit("?"+q)}>{t("Sauvegarder maintenant")}</button>
          <a href={"/api/transactions?"+q}>{t("Transactions CSV")}</a>
        </div>
        {data.items.map(item=>{
          const query="?"+new URLSearchParams({key:state.key,name:item.id});
          return <div className="snapshot" key={item.id}>
            <span>{dateTime(item.ts)} · {fmt(item.size/1048576,2)} MiB</span>
            <a href={"/api/backups/download"+query}>{t("Télécharger")}</a>
            <button disabled={busy} onClick={()=>restore(query)}>{t("Restaurer")}</button>
          </div>;
        })}
        {!data.items.length&&<p>{t("Aucune sauvegarde disponible.")}</p>}
      </>}
      {error&&<p role="alert">{error}</p>}
    </section>
    <section className="card padded">
      <h2>{t("Sauvegardes automatiques")}</h2>
      <form onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);submit("/policy",{enabled:f.has("enabled"),keep:Number(f.get("keep"))})}}>
        <label><input name="enabled" type="checkbox" defaultChecked={data.enabled}/> {t("Chaque jour pour toutes les sessions non archivées")}</label>
        <label>{t("Copies conservées par session")} <input name="keep" type="number" min="1" max="30" required defaultValue={data.keep}/></label>
        <button className="primary" disabled={busy}>{t("Enregistrer")}</button>
      </form>
      <h2>{t("Importer une session")}</h2>
      <p>{t("Choisis un ZIP créé sur cette instance (256 Mio maximum). L’original reste intact.")}</p>
      <input type="file" accept=".zip" aria-label={t("Importer une session")} disabled={busy} onChange={e=>{
        const file=e.target.files[0];e.target.value="";
        if(file)restore("",file);
      }}/>
      <a href="#documentation/docker">{t("Guide des sauvegardes")}</a>
    </section>
  </div>
}

function App() {
  const [state, setState] = useState(null),
    [market, setMarket] = useState({}),
    [pair, displayPair] = useState(pairs[0]),
    [{page,section:requestedSection,copy,newMode},setRoute] = useState(readRoute);
  const [mobile, setMobile] = useState(false),
    [modal, setModal] = useState(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [toast, setToast] = useState(""),
    [progress,setProgress]=useState(""),
    [offline, setOffline] = useState(false);
  const menuButton = useRef(null);
  useEffect(() => {
    if (!mobile) return;
    const button = menuButton.current;
    const desktop = matchMedia("(min-width: 1180px)");
    const close = () => setMobile(false);
    const escape = e => { if (e.key === "Escape") close(); };
    document.querySelector("nav [aria-current]")?.focus();
    desktop.addEventListener("change", close);
    document.addEventListener("keydown", escape);
    return () => {
      desktop.removeEventListener("change", close);
      document.removeEventListener("keydown", escape);
      button?.focus({preventScroll:true});
    };
  }, [mobile]);
  const key = useRef(""),
    loading = useRef(false),
    revision = useRef(0),
    lastMarket = useRef(0);
  const setPair = (p) => {
    displayPair(p);
    try {
      sessionStorage.setItem(sessionStorageKey + ".pair." + state.key, p);
    } catch {
      // Le graphique reste utilisable sans stockage.
    }
  };
  useEffect(()=>{
    function navigate(){
      setRoute(readRoute());
      setMobile(false);
      setModal(null);
      window.scrollTo(0,0);
    }
    window.addEventListener("hashchange",navigate);
    return ()=>window.removeEventListener("hashchange",navigate);
  },[]);
  const go = (i, target) => {
    let path=i;
    if(i==="parametres"){
      const mode=Object.hasOwn(modes,target)?target:state.mode||"duo";
      const tab=Object.hasOwn(modes,target)?"new":target||"general";
      path+="/"+tab+(tab==="new"?"/"+mode:"");
    }
    location.hash=path;
    setMobile(false);
    setModal(null);
  };
  async function load(selected = key.current, force = false) {
    const id = ++revision.current;
    loading.current = true;
    try {
      const refresh = force || Date.now() - lastMarket.current > 60000;
      const [s, m] = await Promise.all([
        api("state?key=" + encodeURIComponent(selected)),
        refresh ? api("market?key=" + encodeURIComponent(selected)) : null,
      ]);
      if (id !== revision.current) return;
      if (m || s.key !== selected) {
        const quotes=s.key !== selected && s.key ? await api("market?key="+encodeURIComponent(s.key)) : m;
        if (id !== revision.current) return;
        setMarket(quotes||{});
        lastMarket.current = Date.now();
      }
      // Older local servers expose only the original BTC + ETH sessions.
      if (!s.pairs) {
        s.pairs = pairs;
        s.mode = "duo";
        s.currency = "EUR";
        s.modes = Object.fromEntries(s.sessions.map(key => [key, "duo"]));
        const c = s.campaign;
        s.timing = c ? {start:c.start,end:c.end,seconds:c.end-c.start,expired:c.finished} : {};
      }
      const sessionChanged = s.key !== key.current || selected !== s.key;
      if (sessionChanged) displayPair(preferredPair(s));
      setState(s);
      if (sessionChanged) {
        try {
          const url = new URL(location.href);
          if (url.searchParams.has("session") && url.searchParams.get("session") !== s.key) {
            if (s.key) url.searchParams.set("session", s.key);
            else url.searchParams.delete("session");
            history.replaceState(null, "", url);
          }
          if (s.key) sessionStorage.setItem(sessionStorageKey, s.key);
          else sessionStorage.removeItem(sessionStorageKey);
        } catch {
          // Stockage désactivé : garder le choix en mémoire.
        }
      }
      key.current = s.key;
      setOffline(false);
      return true;
    } catch (e) {
      if (id === revision.current && selected && e.status === 404) {
        setToast(t("Session introuvable. Affichage de la session par défaut."));
        return load("", true);
      }
      if (id === revision.current) setOffline(true);
    } finally {
      if (id === revision.current) loading.current = false;
    }
  }
  useEffect(() => {
    load(savedSession());
    const interval = setInterval(() => {
      if (!document.hidden && !loading.current) load();
    }, 5000);
    return () => clearInterval(interval);
  }, []);
  useEffect(() => {
    if (toast) {
      const id = setTimeout(() => setToast(""), 3600);
      return () => clearTimeout(id);
    }
  }, [toast]);
  async function send(path, body) {
    setBusy(true);
    setError("");
    setModal(null);
    try {
      let result = await api(path, body, state.token);
      if(result.job){
        const job=result.job;
        do{
          setProgress(result.progress||t("Chargement…"));
          await new Promise(resolve=>setTimeout(resolve,1100));
          result=await api("preparation/"+job);
        }while(result.progress);
        if(result.error)throw new Error(result.error);
      }
      await load(result.key || state.key, true);
      if (result.key) {
        go("accueil");
        setToast(t("Session créée. Le suivi est prêt à démarrer."));

      } else if (path === "ollama" || path==="sessions/duration") {
        setToast(t("Paramètres enregistrés"));
      } else
        setToast(
          {
            start: t("Démarrage du suivi demandé"),
            pause: t("Achats suspendus"),
            resume: t("Pause manuelle levée"),
            stop: t("Arrêt demandé"),
          }[body.action],
        );
    } catch (e) {
      setError(e.message);
    } finally {
      setProgress("");
      setBusy(false);
    }
  }
  const command = (action) => send("command", { key: state.key, action });
  const swap = async (k) => {
    setModal(null);
    setBusy(true);
    setMobile(false);
    setError("");
    await load(k, true);
    setBusy(false);
  };
  if (!state)
    return (
      <main className="splash">
        <AtlasMark/>
        {offline ? t("Serveur local indisponible") : t("Chargement de CrypTrading…")}
        {offline && (
          <button className="primary" onClick={() => load()}>
            {t("Réessayer")}
          </button>
        )}
      </main>
    );
  const showStatus = ["accueil","portefeuilles","agents","actualites","journal"].includes(page);
  const settingsSections = ["general","risk","new","notifications","backups",...(state.relay ? ["ai","sources"] : [])];
  const section = page === "parametres" && !settingsSections.includes(requestedSection)
    ? "general" : requestedSection;
  const agentProps = { state, pair, go },
    stopped = !state.active;
  const [status, statusText] = simulationStatus(state, offline);
  const guarded = state.portfolios
    .filter((p) => p.halted || p.daily)
    .map((p) => label(p.name));
  return (
    <div className="layout">
      {mobile && <div className="shade" onClick={() => setMobile(false)} />}
      <aside id="navigation" className={mobile ? "open" : ""}>
        <div className="brand" title="CrypTrading">
          <AtlasMark/>CrypTrading
          {mobile && <button className="menuClose" aria-label={t("Fermer")} onClick={()=>setMobile(false)}><X size={20}/></button>}
        </div>
        <nav>
          {Object.entries(nav).map(([i,[title,Icon]])=>(
            <React.Fragment key={title}>
              {i === "accueil" && <div className="navtitle">{t("Pilotage")}</div>}
              {i === "agents" && <div className="navtitle">{t("Analyse")}</div>}
              {i === "sessions" && <div className="navtitle">Administration</div>}
              <button
                title={title}
                aria-label={title}
                aria-current={page === i ? "page" : undefined}
                onClick={() => go(i)}
              >
                <Icon size={18} />
                <span>{({accueil:enUI?"Overview":"Accueil",services:"Services",documentation:"Docs"})[i] || title}</span>
              </button>
            </React.Fragment>
          ))}
        </nav>
      </aside>
      <main inert={mobile}>
        <header className={page === "accueil"?"front":""}>
          <div className="title">
            <span className="phoneBrand"><AtlasMark/>CrypTrading</span>
            <button
              ref={menuButton} aria-controls="navigation" aria-expanded={mobile}
              aria-label="Menu"
              className="mobile"
              onClick={() => setMobile(true)}
            >
              <Menu size={21} />
            </button>
            <h1>{nav[page][0]}</h1>
            <span className="simulationStatus" data-state={status} role="status">
              {statusText}
            </span>
          </div>
          {state.key && <button className="session" disabled={busy} aria-haspopup="dialog"
            aria-label={t("Changer de session · ")+modes[state.mode]+" · "+sessionName(state,state.key)}
            title={sessionTitle(state,state.key)} onClick={()=>setModal("session")}>
            <Layers size={17}/>
            <strong>{modes[state.mode]}</strong>
            <span>{sessionName(state,state.key)}</span>
            <ChevronDown size={16}/>
          </button>}
          <div className="controls">
            <button
              className="refresh"
              disabled={busy}
              title={t("Actualiser")}
              aria-label={t("Actualiser")}
              onClick={async () => {
                setBusy(true);
                const ok = await load(state.key, true);
                setBusy(false);
                if (ok) setToast(t("Affichage actualisé"));
              }}
            >
              <RefreshCw size={17} />
            </button>
            {showStatus && <>
            {stopped && !state.campaign ? (
              <button
                className="primary"
                disabled={busy || offline}
                onClick={() => !state.key?go("parametres",state.mode):state.timing?.expired?go("parametres","risk"):setModal("start")}
              >
                <Play size={15} fill="currentColor" />
                {state.timing?.expired?(enUI?"Extend":"Prolonger"):state.key ? t("Démarrer") : t("Créer")}
              </button>
            ) : null}
            </>}
            {state.key && (state.active || state.paused) && !state.campaign?.finished && (
              <button className={"purchaseToggle "+(state.paused?"green":"amber")}
                disabled={busy || offline}
                onClick={()=>state.paused ? setModal("resume") : command("pause")}>
                {state.paused ? <Play size={15}/> : <Pause size={15}/>}
                {state.paused ? t("Reprendre les achats") : t("Suspendre les achats")}
              </button>
            )}
          </div>
        </header>
        <div className="content">
          {(offline || error || state.error) && (
            <div className="warning">
              <CircleAlert size={18} />
              {offline
                ? t("Serveur indisponible. Dernières données connues affichées.")
                : error || state.error}
              <button onClick={() => setError("")}>
                <X size={15} />
              </button>
            </div>
          )}
          {showStatus && guarded.length > 0 && (
            <div className="warning">
              <CircleAlert size={18} />
              {t("Suspension automatique des achats ·")} {guarded.join(", ")}
            </div>
          )}
          {showStatus && state.active && !state.news.healthy && <NewsWarning relay={state.relay} news={state.news} now={state.now} />}
          {(page === "accueil" || page === "agents") && hasBasket(state) && (
            <Basket {...{ state, market, pair, setPair }} />
          )}
          {page === "accueil" && <Market {...{ market, pair, setPair, state }} />}
          {page === "accueil"&&!state.campaign&&state.timing?.end&&<div className="manualdeadline"><Clock3 size={16}/>{state.timing.expired?t("Suivi terminé"):t("Fin prévue")} · {dateTime(state.timing.end)}</div>}
          {page === "accueil" && state.campaign && (
            <Campaign state={state} open={() => setModal("reports")} />
          )}
          {page === "accueil" && (
            <div className="overview">
              <PortfolioTable state={state} select={setModal} go={go} />
              <Agents {...agentProps} />
              <News state={state} go={go} />
            </div>
          )}
          {page === "portefeuilles" && <Wallets state={state} select={setModal} />}
          {page === "agents" && (
            <React.Fragment key={state.key}>
              {!hasBasket(state) && <PairTabs state={state} pair={pair} setPair={setPair} />}
              <Agents {...agentProps} full />
              {state.key&&<Impact state={state}/>}
              <Journal state={state} agents />
            </React.Fragment>
          )}
          {page === "actualites" && <News state={state} full go={go} />}
          {page === "journal" && <Journal key={state.key} state={state} />}
          {page === "comparateur" && <Comparison state={state} key={state.key}/>}
          {page === "sessions" && <SessionManager reload={load} manage={async k=>{if(k===state.key || await load(k,true))go("parametres","risk")}} state={state} go={go} refresh={()=>load(state.key,true)} notify={setToast}/>}
          {page === "documentation" && <Guide topic={section} margin={fmt(state.margin)}/> }
          {page === "services" && <><FreqtradeStatus data={state.freqtrade}/><ServiceStatus state={state}/></>}
          {page === "parametres" && <>
            <div className="settingtabs">
              <button aria-pressed={section==="general"} onClick={()=>go("parametres","general")}><Settings size={17}/>{t("Général")}</button>
              <button aria-pressed={section==="risk"||section==="new"} onClick={()=>go("parametres","risk")}><ShieldCheck size={17}/>{t("Sessions et risque")}</button>
              {state.relay && <button aria-pressed={section==="ai"} onClick={()=>go("parametres","ai")}><BrainCircuit size={17}/>{t("Intelligence artificielle")}</button>}
              {state.relay && <button aria-pressed={section==="sources"} onClick={()=>go("parametres","sources")}><Newspaper size={17}/>Sources</button>}
              <button aria-pressed={section==="notifications"} onClick={()=>go("parametres","notifications")}><Bell size={17} aria-hidden="true"/>Notifications</button>
              <button aria-pressed={section==="backups"} onClick={()=>go("parametres","backups")}><Archive size={17}/>{t("Sauvegardes")}</button>
            </div>
            {section==="backups"?<Backups state={state} key={state.key} load={load} notify={setToast}/>:section==="notifications"?<Notifications state={state} notify={setToast}/>:section==="general"?<GeneralSettings state={state}/>:section==="sources"?<SourceManager state={state} refresh={()=>load(state.key,true)}/>:section==="ai" && state.relay ? <>
              <p className="settingsintro">{t("Ces réglages s’appliquent aux actualités de toutes les sessions BTC + ETH et Multicrypto.")}</p>
              <InferenceSettings state={state} submit={send} busy={busy} refresh={()=>load(state.key,true)} notify={setToast}/>
            </> :
            <>
              <div className="sessionviews">
                <button disabled={!state.key} aria-pressed={section!=="new"&&!!state.key} onClick={()=>go("parametres","risk")}><Layers size={16}/>{enUI?"Current session":"Session actuelle"}</button>
                <button aria-pressed={section==="new"||!state.key} onClick={()=>go("parametres",state.mode)}><Plus size={16}/>{t("Nouvelle session")}</button>
              </div>
              {section==="new"||!state.key?
                <Risk copy={copy&&state.key&&state.mode===newMode} progress={progress} mode={newMode} setMode={()=>setRoute(readRoute())} key={state.key+copy} state={state} submit={send} busy={busy}/>:
                <CurrentSession state={state} busy={busy||offline} submit={send} stop={()=>setModal("stop")}/>}
            </>}
          </>}
        </div>
      </main>
      {toast && (
        <div className="toast" role="status">
          <CircleCheck size={18} />
          {toast}
        </div>
      )}
      {modal !== null && (
        <Modal close={() => setModal(null)}>
          {typeof modal === "number" ? (
            <WalletDetail currency={state.currency} p={state.portfolios[modal]} index={modal} />
          ) : modal === "reports" && state.campaign ? (
            <Reports state={state} />
          ) : modal === "session" ? (
            <>
              <h2>{t("Changer de session")}</h2>
              {Object.entries(modes).filter(([id])=>state.sessions.some(k=>state.modes[k]===id)).map(([id, title]) => (
                <section key={id} className="sessiongroup">
                  <h3>{title} · {id === "duo" ? 2 : "1–24"} {language==="en"?"assets":"actifs"}</h3>
                  {state.sessions.filter(k => state.modes[k] === id).map(k => (
                    <button className="sessionitem" key={k} aria-label={title + " · " + sessionTitle(state,k)} onClick={() => swap(k)}>
                      {sessionTitle(state,k)}{state.key === k && <Check size={17} />}
                    </button>
                  ))}
                </section>
              ))}
              <button className="link managesessions" onClick={()=>go("sessions")}>{t("Gérer les sessions")} <ArrowRight size={15}/></button>
            </>
          ) : (
            <>
              <h2>
                {
                  {
                    start: t("Démarrer le suivi"),
                    stop: t("Arrêter le suivi"),
                    resume: t("Reprendre les achats"),
                  }[modal]
                }
              </h2>
              <p>
                {modes[state.mode]} · {sessionTitle(state, state.key)}
              </p>
              <p>
                {
                  {
                    start:
                      state.provider === "openrouter"
                        ? state.relay?.enabled ? t("Les titres publics seront analysés par Ollama, avec OpenRouter en secours.") : t("Les titres publics seront transmis à OpenRouter. Les achats Actualités et Complet seront suspendus si le filtre est indisponible.")
                        : state.provider === "openai"
                        ? t("Le suivi enverra les titres RSS publics à OpenAI pour classification. Des frais API peuvent s’appliquer. Les portefeuilles restent simulés localement.")
                        : t("Les cinq portefeuilles utiliseront les cours publics de Kraken et les titres RSS analysés par Ollama. Aucun ordre réel ne sera envoyé. Le suivi fonctionne tant que le serveur local reste ouvert."),
                    stop: state.campaign
                      ? (enUI?"This ends the campaign permanently. Simulated stops will no longer run.":"Cette action clôt définitivement la campagne et désactive la reprise automatique. Les stops fictifs cessent de fonctionner.")
                      : t("La surveillance des cours et des stops fictifs cessera. Pour conserver les protections, suspendez uniquement les achats."),
                    resume:
                      t("Les cinq portefeuilles pourront de nouveau proposer des achats. Les plafonds de risque et les suspensions automatiques restent actifs."),
                  }[modal]
                }
              </p>
              <div className="dialogactions">
                <button onClick={() => setModal(null)}>{t("Annuler")}</button>
                <button className="primary" onClick={() => command(modal)}>
                  {
                    {
                      start: t("Lancer la simulation"),
                      stop: t("Arrêter"),
                      resume: t("Reprendre"),
                    }[modal]
                  }
                </button>
              </div>
            </>
          )}
        </Modal>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")).render(<Access />);
