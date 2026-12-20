# -*- coding: utf-8 -*-
"""Stage 5 UI adapter: exposes exact-slice preview; UI is only a consumer, not a solver."""
from .data_loader import DataStore
from .slice_config import load_slice, build_request
from .beam_solver import beam_search
from .schema import ObjectiveSpec, InitialState, RandomSpec
from .data_loader import request_from_account
import json

def run_exact_slice_preview(*, av_window=260.0, beam_width=64):
    store=DataStore(); cfg=load_slice(); req,missing=build_request(cfg,store,av_window=float(av_window))
    if missing:
        return {"status":"insufficient_info","mode":"approx","proven_optimal":False,"missing_fields":[m.to_dict() if hasattr(m,"to_dict") else str(m) for m in missing],"unmodeled_for_request":[],"capability_gaps":[],"assumptions":[],"timeline":[]}
    res=beam_search(req,store,beam_width=int(beam_width),max_depth=80,time_limit_ms=10000,max_nodes=200000)
    tl=[]
    for rec in res.timeline:
        tl.append({"step":rec.step,"av":round(float(rec.av),3),"actor":rec.actor_name,"action":rec.action_type,"targets":list(rec.target_ids),"damage":round(float(rec.damage_delta),2),
                   "effects":len(rec.effect_log),"note":"；".join(str(e.get("op")) for e in rec.effect_log[:6])})
    return {"status":res.status,"mode":res.search.mode,"proven_optimal":bool(res.search.proven_optimal),"beam_width":res.search.beam_width or int(beam_width),
            "elapsed_ms":round(float(res.search.elapsed_ms),1),"total_damage":round(float(res.objective.get("total_damage",0.0)),2),
            "unmodeled_for_request":list(res.unmodeled_for_request),"capability_gaps":list(res.capability_gaps),"assumptions":list(res.assumptions),
            "timeline":tl,"note":"exact_slice_v1 milestone slice (not full real account; eidolon assumptions in slice config)"}


def _active_unmodeled(team_chars, store):
    """Map active account mechanics to manifest U/P entries (exact slice only supports E/N)."""
    from pathlib import Path
    mf=json.loads((Path(__file__).with_name("slices") / "mechanism_manifest.json").read_text(encoding="utf-8"))
    out=[]
    for ch in team_chars:
        cid=str(ch.get("id") or "")
        cdef=store.get_character(cid)
        if cdef is None:
            out.append(f"unknown character data: {ch.get('name') or cid}"); continue
        for sid in (cdef.get("skill_variants",{}).get("base",{}).get("skills") or {}):
            st=(mf.get("skills",{}).get(cid) or {}).get(str(sid))
            if st in ("U","P"): out.append(f"{ch.get('name')}: skill {sid} ({st})")
        for tr in (cdef.get("skill_variants",{}).get("base",{}).get("traces") or []):
            tid=str(tr.get("trace_id")); st=(mf.get("traces",{}).get(cid) or {}).get(tid)
            if st in ("U","P") and tr.get("description"): out.append(f"{ch.get('name')}: trace {tid} ({st})")
        for rank in range(1,int(ch.get("rank") or 0)+1):
            st=(mf.get("eidolons",{}).get(cid) or {}).get(str(rank))
            if st in ("U","P"): out.append(f"{ch.get('name')}: E{rank} ({st})")
        lc=(ch.get("light_cone") or {}).get("name")
        if lc:
            lid=next((str(k) for k,v in store.records.get("light_cones.json",{}).items() if v.get("name")==lc), "") if hasattr(store,"records") else ""
            st=mf.get("light_cones",{}).get(lid)
            if isinstance(st,dict): st=st.get("status")
            if st in ("U","P"): out.append(f"{ch.get('name')}: light cone {lc} ({st})")
        for rs in ch.get("relic_sets") or []:
            name=rs.get("name"); cnt=int(rs.get("count") or 0)
            rid=next((str(k) for k,v in store.records.get("relic_sets.json",{}).items() if v.get("name")==name), "") if hasattr(store,"records") else ""
            for piece in ("2","4"):
                if int(piece)<=cnt:
                    st=(mf.get("relic_sets",{}).get(rid) or {}).get(piece)
                    if st in ("U","P"): out.append(f"{ch.get('name')}: relic {name} {piece}pc ({st})")
    return sorted(set(out))

def run_account_team_preview(team_chars, *, av_window=260.0, beam_width=64):
    """Run the new solver on the currently selected account team (account cache fills UnitConfig only)."""
    team=[c for c in (team_chars or []) if c]
    if not team:
        return {"status":"insufficient_info","mode":"approx","proven_optimal":False,"error":"请先选择配队角色。","missing_fields":[],"unmodeled_for_request":[],"capability_gaps":[],"assumptions":[],"timeline":[],"note":"当前账号所选配队 · 新求解器"}
    store=DataStore(); profile={"characters":team}
    req,missing=request_from_account(profile,list(range(len(team))),store,enemy_id="training_v1",
        objective=ObjectiveSpec(type="expected_damage_in_window",av_window=float(av_window)),
        initial_state=InitialState(skill_points=3.0,energy={}),random=RandomSpec(crit_model="expected",seed=None))
    gaps=_active_unmodeled(team,store)
    if missing:
        return {"status":"insufficient_info","mode":"approx","proven_optimal":False,
                "error":"配置缺失：" + "；".join(getattr(m,"reason",str(m)) for m in missing[:6]),
                "missing_fields":[{"path":getattr(m,"path",""),"reason":getattr(m,"reason",""),"needed_for":getattr(m,"needed_for","")} for m in missing],
                "unmodeled_for_request":gaps,"capability_gaps":[],"assumptions":[],"timeline":[],
                "note":"当前账号所选配队 · 新求解器（配置不足，未计算）"}
    res=beam_search(req,store,beam_width=int(beam_width),max_depth=80,time_limit_ms=10000,max_nodes=200000)
    tl=[{"step":r.step,"av":round(float(r.av),3),"actor":r.actor_name,"action":r.action_type,"targets":list(r.target_ids),
         "damage":round(float(r.damage_delta),2),"effects":len(r.effect_log),"note":"；".join(str(e.get("op")) for e in r.effect_log[:6])} for r in res.timeline]
    unmodeled=sorted(set(gaps) | set(res.unmodeled_for_request))
    return {"status":"approx","mode":"approx","proven_optimal":False,"beam_width":res.search.beam_width or int(beam_width),
            "elapsed_ms":round(float(res.search.elapsed_ms),1),"total_damage":round(float(res.objective.get("total_damage",0.0)),2),
            "unmodeled_for_request":unmodeled,"capability_gaps":list(res.capability_gaps),"assumptions":list(res.assumptions),
            "timeline":tl,"note":"当前账号所选配队 · 新求解器 approx（真实账号配置；未建模项见下；非最优保证）"}
