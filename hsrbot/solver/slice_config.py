# -*- coding: utf-8 -*-
"""Exact-slice configuration validator: DEFAULT REJECT unexecuted active mechanics."""
from __future__ import annotations
import json
from pathlib import Path
from .schema import SolverResult, SearchInfo, MissingField, finalize_status

HERE = Path(__file__).resolve().parent
DEFAULT_SLICE = HERE / "slices" / "exact_slice_v1.json"
MANIFEST = HERE / "slices" / "mechanism_manifest.json"
DATA = HERE / "data" / "characters.json"

def load_slice(path=DEFAULT_SLICE):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def _manifest():
    return json.loads(Path(MANIFEST).read_text(encoding="utf-8"))

def _chars():
    return json.loads(Path(DATA).read_text(encoding="utf-8"))["records"]

def activation_manifest(cfg):
    """Build the auditable list of enabled mechanisms and their coverage status."""
    mf=_manifest(); records=_chars(); entries=[]
    def add(path, kind, cid, ref, status, rationale=""):
        entries.append({"path":path,"kind":kind,"character_id":cid,"ref":ref,"status":status,"rationale":rationale})
    for i,c in enumerate(cfg.get("characters") or []):
        cid=str(c.get("id")); rec=records.get(cid)
        if rec is None:
            add(f"characters[{i}]","unknown_character",cid,cid,"U","character id not in data table"); continue
        variant=rec.get("skill_variants",{}).get("base",{})
        disabled=set(c.get("disabled_traces") or [])
        for sid,sk in (variant.get("skills") or {}).items():
            if sk.get("type")=="technique":
                continue
            status=(mf.get("skills",{}).get(cid) or {}).get(sid,"UNKNOWN")
            add(f"characters[{i}].skills.{sid}","skill",cid,sid,status,"data skill active")
        for tr in variant.get("traces") or []:
            tid=str(tr.get("trace_id"))
            if tid in disabled:
                continue
            if not tr.get("description"):
                continue  # stat trace already reflected in account panel
            status=(mf.get("traces",{}).get(cid) or {}).get(tid,"UNKNOWN")
            add(f"characters[{i}].traces.{tid}","trace",cid,tid,status,"enabled trace")
        for rank in range(1,int(c.get("eidolon") or 0)+1):
            status=(mf.get("eidolons",{}).get(cid) or {}).get(str(rank),"UNKNOWN")
            add(f"characters[{i}].eidolons.E{rank}","eidolon",cid,f"E{rank}",status,"enabled by eidolon level")
        lc=c.get("light_cone_id")
        if lc:
            st=mf.get("light_cones",{}).get(str(lc),"UNKNOWN")
            status=st.get("status") if isinstance(st,dict) else st
            add(f"characters[{i}].light_cone.{lc}","light_cone",cid,str(lc),status,"equipped light cone")
        for rid,count in (c.get("relic_set_counts") or {}).items():
            for piece in ("2","4"):
                if int(piece)<=int(count):
                    st=(mf.get("relic_sets",{}).get(str(rid)) or {}).get(piece,"UNKNOWN")
                    status=st.get("status") if isinstance(st,dict) else st
                    add(f"characters[{i}].relic.{rid}.{piece}","relic_set",cid,f"{rid}:{piece}",status,"equipped relic set pieces")
    return entries

def validate_slice(cfg):
    """Return blocking failures. U/P entries fail unless explicitly proven not to affect this slice."""
    mf=_manifest(); failures=[]; entries=activation_manifest(cfg)
    for e in entries:
        st=e["status"]
        if st=="E" or st=="N":
            continue
        if st=="P":
            # P is allowed only when manifest explicitly proves the unmodeled portion cannot trigger in slice.
            if e["kind"]=="light_cone":
                info=mf.get("light_cones",{}).get(e["ref"],{})
                if isinstance(info,dict) and info.get("can_trigger_in_slice") is False:
                    continue
            failures.append({"path":e["path"],"status":st,"reason":"partial/unmodeled mechanism may trigger in slice"})
            continue
        if st=="U":
            # Default reject; only explicit "does not affect objective" ruling is allowed (none in current manifest).
            failures.append({"path":e["path"],"status":st,"reason":"enabled unexecuted mechanism (not proven not-affecting)"})
            continue
        failures.append({"path":e["path"],"status":st,"reason":"unknown coverage status; default reject"})
    # explicit no-proc rule for Bronya E1 for exact slice
    for i,c in enumerate(cfg.get("characters") or []):
        if c.get("id")=="1101" and int(c.get("eidolon") or 0)>0:
            failures.append({"path":f"characters[{i}].eidolon","status":"U","reason":"Bronya eidolon>0 enables proc; exact slice forbids proc"})
    enemy=cfg.get("enemy") or {}
    if enemy.get("enemy_attacks_deal_damage") is not False or enemy.get("can_be_killed") is not False:
        failures.append({"path":"enemy","status":"U","reason":"exact slice requires non-lethal/no-attack enemy"})
    if not cfg.get("unmodeled_for_request")==[]:
        failures.append({"path":"unmodeled_for_request","status":"U","reason":"slice config asserts nonempty unmodeled_for_request"})
    return failures

def probe_result(cfg=None):
    cfg=cfg or load_slice()
    failures=validate_slice(cfg)
    if failures:
        r=SolverResult(status="insufficient_info", missing_fields=[MissingField(f["path"],"exact_slice","slice validation failed",reason=f["reason"]) for f in failures])
        r.unmodeled_for_request=[f"{f['path']}:{f['reason']}" for f in failures]
        return r
    r=SolverResult(status="approx", search=SearchInfo(mode="exact", proven_optimal=False))
    r.objective=dict(cfg.get("objective") or {})
    r.assumptions=list(cfg.get("assumptions") or [])
    r.unmodeled_for_request=[]
    r.capability_gaps=list(r.capability_gaps)
    r.slice_activation_manifest=activation_manifest(cfg)
    return r


def build_request(cfg, store, av_window=None):
    """Build a real SolverRequest from an exact slice config (stats are account-panel inputs)."""
    from .schema import ObjectiveSpec, InitialState, RandomSpec
    from .data_loader import request_from_account
    profile={"characters":[]}
    for c in cfg.get("characters") or []:
        cdef=store.get_character(str(c.get("id"))) or {}
        lc=c.get("light_cone_id"); lc_acct=None
        if lc:
            ld=store.get_light_cone(str(lc)) or {}
            lc_acct={"name":ld.get("name",""),"rank":int(c.get("light_cone_superimposition") or 1),"level":80}
        relic=[]
        for rid,count in (c.get("relic_set_counts") or {}).items():
            rd=store.get_relic_set(str(rid)) or {}
            relic.append({"name":rd.get("name",""),"count":int(count)})
        profile["characters"].append({"id":str(c.get("id")),"name":c.get("name") or cdef.get("name",""),"level":int(c.get("level") or 80),"rank":int(c.get("eidolon") or 0),"path":cdef.get("path",""),"element":cdef.get("element",""),"skills":[{"type":k,"level":v} for k,v in (c.get("skill_levels") or {}).items()],"stats":list(c.get("stats") or []),"light_cone":lc_acct,"relic_sets":relic})
    enemy=cfg.get("enemy") or {}; init=cfg.get("initial_state") or {}; obj=cfg.get("objective") or {}; rnd=cfg.get("random") or {}
    req,missing=request_from_account(profile,list(range(len(profile["characters"]))),store,
        enemy_id=enemy.get("enemy_id","training_v1"),
        objective=ObjectiveSpec(type=obj.get("type","expected_damage_in_window"),av_window=float(av_window if av_window is not None else obj.get("av_window",150.0))),
        initial_state=InitialState(skill_points=float(init.get("skill_points",3.0)),energy=dict(init.get("energy") or {}),enemy_hp=init.get("enemy_hp")),
        random=RandomSpec(crit_model=rnd.get("crit_model","expected"),seed=rnd.get("seed")))
    return req,missing
