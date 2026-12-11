
from __future__ import annotations
from pathlib import Path
from typing import Optional
import json
import numpy as np
import pandas as pd


def load_wti_series(path: str | Path) -> pd.DataFrame:
    """Load FRED DCOILWTICO safely, treating '.' holiday markers as missing.

    Missing observations remain NaN. This module does not silently forward-fill
    an external source; callers must explicitly choose such a policy.
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"WTI file not found: {p}")
    df = pd.read_csv(p, na_values=["."])
    df.columns = [str(c).strip() for c in df.columns]
    date_col = next((c for c in df.columns if c.lower() in {"date", "observation_date"}), df.columns[0])
    value_col = next((c for c in df.columns if c.lower() not in {date_col.lower(), "date", "observation_date"}), df.columns[-1])
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
    df[value_col] = pd.to_numeric(df[value_col], errors="coerce")
    if df[date_col].isna().all():
        raise ValueError("WTI file contains no parseable dates")
    return df[[date_col, value_col]].rename(columns={date_col: "Date", value_col: "DCOILWTICO"}).sort_values("Date").reset_index(drop=True)


def load_current_context(data_dir: str | Path) -> dict:
    """Load optional current-market context without feeding it into frozen ML."""
    d=Path(data_dir)
    out={"status":"ok","sources":{}}
    wti=d/"DCOILWTICO (1).csv"
    if wti.exists():
        try:
            x=load_wti_series(wti)
            x=x.dropna(subset=["Date","DCOILWTICO"]).sort_values("Date")
            if not x.empty:
                out["sources"]["WTI"]={"date":str(x["Date"].iloc[-1].date()),"value_usd_bbl":float(x["DCOILWTICO"].iloc[-1]),"file":"DCOILWTICO (1).csv"}
        except Exception as exc:
            out["status"]="partial"
            out.setdefault("warnings",[]).append(f"WTI context unavailable: {exc}")
    cmo=d/"CMO-Historical-Data-Monthly.xlsx"
    if cmo.exists():
        try:
            raw=pd.read_excel(cmo, sheet_name="Monthly Prices", header=None)
            if raw.shape[0]>=7 and raw.shape[1]>=2:
                header_row=next((i for i in range(min(12,len(raw))) if raw.iloc[i].astype(str).str.contains("Crude oil, Brent",regex=False).any() and raw.iloc[i].astype(str).str.contains("Coal, Australian",regex=False).any()), None)
                if header_row is None:
                    raise ValueError("CMO layout changed: could not locate Brent/Australian coal headers")
                headers=raw.iloc[header_row].fillna("").astype(str)
                brent=[i for i,h in headers.items() if "Crude oil, Brent" in h]
                coal=[i for i,h in headers.items() if "Coal, Australian" in h]
                if len(brent)!=1 or len(coal)!=1:
                    raise ValueError("CMO layout ambiguous: expected exactly one Brent and one Australian coal column")
                candidate_rows=raw.iloc[header_row+1:,0].astype(str).str.match(r"^\d{4}M\d{2}$")
                if not candidate_rows.any():
                    raise ValueError("CMO layout changed: no monthly observation rows found")
                first_data_row=int(candidate_rows[candidate_rows].index[0])
                c=raw.iloc[first_data_row:,[0,brent[0],coal[0]]].copy(); c.columns=["month","Brent","Australian_Coal"]
                c["month"]=pd.to_datetime(c["month"].astype(str).str.replace("M","-",regex=False), errors="coerce")
                for col in ["Brent","Australian_Coal"]: c[col]=pd.to_numeric(c[col],errors="coerce")
                c=c.dropna().sort_values("month")
                if not c.empty:
                    r=c.iloc[-1]
                    out["sources"]["CMO"]={"month":str(pd.Timestamp(r.month).date()),"brent_usd_bbl":float(r.Brent),"australian_coal_usd_t":float(r.Australian_Coal),"file":"CMO-Historical-Data-Monthly.xlsx"}
        except Exception as exc:
            out["status"]="partial"
            out.setdefault("warnings",[]).append(f"CMO context unavailable: {exc}")
    out["merge_policy"]="Context sources are independently parsed; no inner join with historical BDI is performed."
    out["note"]="Context only; not injected into frozen v7 ML forecasts. Use approved live feeds before operational deployment."
    return out


def attach_freshness(context: dict, asof: Optional[pd.Timestamp]=None) -> dict:
    asof=pd.Timestamp(asof or pd.Timestamp.utcnow()).tz_localize(None)
    result=json.loads(json.dumps(context))
    for src,meta in result.get("sources",{}).items():
        ds=meta.get("date") or meta.get("month")
        if ds:
            dt=pd.Timestamp(ds)
            meta["age_days"]=(asof.normalize()-dt.normalize()).days
    return result
