# -*- coding: utf-8 -*-
import unittest

from hsrbot.solver.battle_sim import SimAction
from hsrbot.solver.data_loader import DataStore
from hsrbot.solver.schema import RandomSpec
from hsrbot.solver.state import StatusState
from hsrbot.solver.tests.test_effects_integration import account, build


class Stage2bPassiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = DataStore()

    def test_himeko_talent_follow_up_is_immediate_action_record_without_consuming_turn(self):
        sim = build(self.store, [account(self.store, "1003", speed=200.0)])
        himeko = sim.state.units[0]
        self.assertEqual(himeko.resources.get("himeko_charge"), 1.0, "data initial_resources must initialize charge")
        himeko.resources["himeko_charge"] = 3.0
        av_before = sim.state.now_av
        ap_before = himeko.action_points
        r_main = sim.execute_action(SimAction("1003", "basic", ("training_v1",)))
        self.assertEqual(len(sim.timeline), 2)
        r_follow = sim.timeline[1]
        self.assertEqual(r_main.action_type, "basic")
        self.assertEqual(r_follow.action_type, "follow_up")
        self.assertEqual(r_follow.actor_id, "1003")
        self.assertAlmostEqual(r_follow.av, r_main.av)
        self.assertAlmostEqual(r_follow.av, sim.state.now_av)
        self.assertGreater(r_follow.damage_delta, 0.0)
        self.assertEqual([e.get("op") for e in r_follow.effect_log], ["damage"])
        self.assertEqual(r_follow.effect_log[0]["packet"]["tags"], ["follow_up"])
        self.assertNotIn("himeko_charge", himeko.resources, "talent consumes all charge when follow-up fires")
        # follow-up is immediate and must not consume another normal turn / action points
        self.assertAlmostEqual(himeko.action_points, ap_before)
        self.assertEqual(sim.next_actor().actor_id, "1003")
        self.assertAlmostEqual(sim.next_actor().wait_av, 50.0, places=4)
        self.assertAlmostEqual(sim.state.now_av, r_main.av)
        self.assertAlmostEqual(r_main.damage_cumulative, r_main.damage_delta)
        self.assertAlmostEqual(r_follow.damage_cumulative, r_main.damage_cumulative + r_follow.damage_delta)

    def test_tingyun_blessing_additional_damage_separate_instance_and_independent_crit_roll(self):
        # Tingyun acts first at 50 AV and buffs Himeko; Himeko (speed 100) then attacks at 100 AV.
        ting = account(self.store, "1202", speed=200.0)
        himeko = account(self.store, "1003", speed=100.0)
        sim = build(self.store, [ting, himeko])
        r_buff = sim.execute_action(SimAction("1202", "skill", ("1003",)))
        self.assertTrue(any(e.get("status_id") == "char:1202:blessing" and e.get("target_id") == "1003" for e in r_buff.effect_log))
        self.assertTrue(any(e.get("status_id") == "stat:attack_flat" for e in r_buff.effect_log), "capped attack buff should be converted to flat attack at the cap")
        # Tingyun (speed 200) acts again at 100 AV; let her wait, then enemy acts at 100 AV (tie before Himeko), then Himeko at 100 AV.
        self.assertEqual(sim.next_actor().actor_id, "1202")
        sim.execute_action(SimAction("1202", "wait"))
        self.assertEqual(sim.next_actor().actor_type, "enemy")
        sim.execute_action(SimAction("training_v1", "enemy_action"))
        self.assertEqual(sim.next_actor().actor_id, "1003")
        r_main = sim.execute_action(SimAction("1003", "basic", ("training_v1",)))
        self.assertEqual(sum(1 for e in r_main.effect_log if e.get("op") == "damage"), 1)
        self.assertEqual(sum(1 for e in r_main.effect_log if e.get("op") == "additional_damage"), 1)
        main_packet = next(e["packet"] for e in r_main.effect_log if e.get("op") == "damage")
        add_packet = next(e["packet"] for e in r_main.effect_log if e.get("op") == "additional_damage")
        self.assertEqual(add_packet["tags"], ["additional_damage", "skill 120202 blessing"])
        self.assertAlmostEqual(r_main.damage_delta, main_packet["dealt_damage"] + add_packet["dealt_damage"], places=6)
        self.assertGreater(add_packet["dealt_damage"], 0.0)
        self.assertNotEqual(main_packet["multiplier"], add_packet["multiplier"], "additional must not inherit main attack multiplier")
        # element/defense/resistance/current attack stats are separate compute calls; fixed crit rolls must be independent.
        found_different_rolls = False
        for seed in range(1, 120):
            sim_fixed = build(self.store, [account(self.store, "1202", speed=200.0), account(self.store, "1003", speed=100.0, crit_rate="50.0%", crit_damage="100.0%")], random_spec=RandomSpec(crit_model="fixed", seed=seed))
            sim_fixed.execute_action(SimAction("1202", "skill", ("1003",)))
            sim_fixed.execute_action(SimAction("1202", "wait"))
            sim_fixed.execute_action(SimAction("training_v1", "enemy_action"))
            rf = sim_fixed.execute_action(SimAction("1003", "basic", ("training_v1",)))
            mp = next(e["packet"] for e in rf.effect_log if e.get("op") == "damage")
            ap = next(e["packet"] for e in rf.effect_log if e.get("op") == "additional_damage")
            self.assertEqual(mp["crit_model"], "fixed")
            self.assertEqual(ap["crit_model"], "fixed")
            self.assertIsNotNone(mp["crit_roll"])
            self.assertIsNotNone(ap["crit_roll"])
            if mp["crit_roll"] != ap["crit_roll"]:
                found_different_rolls = True
                break
        self.assertTrue(found_different_rolls, "additional damage must use its own crit roll, not main attack's result")

    def test_tingyun_own_attack_triggers_talent_additional_damage_from_blessed_ally(self):
        ting = account(self.store, "1202", speed=200.0)
        himeko = account(self.store, "1003", speed=100.0)
        sim = build(self.store, [ting, himeko])
        sim.execute_action(SimAction("1202", "skill", ("1003",)))
        # Tingyun at 100 AV (speed 200) acts before Himeko; her own attack triggers blessed Himeko's extra talent damage.
        self.assertEqual(sim.next_actor().actor_id, "1202")
        r = sim.execute_action(SimAction("1202", "basic", ("training_v1",)))
        adds = [e for e in r.effect_log if e.get("op") == "additional_damage"]
        self.assertEqual(len(adds), 1)
        self.assertEqual(adds[0]["source_id"], "1003", "the damage source is the blessed ally, not Tingyun")
        self.assertEqual(adds[0]["packet"]["tags"], ["additional_damage", "talent 120204"])
        self.assertGreater(adds[0]["damage"], 0.0)

    def test_eidolon_level_gate_is_read_from_account_config_and_not_assumed(self):
        ting_e0 = account(self.store, "1202", speed=120.0, eidolon=0)
        ting_e6 = account(self.store, "1202", speed=120.0, eidolon=6)
        sim0 = build(self.store, [ting_e0], energy={"1202": 130.0})
        sim6 = build(self.store, [ting_e6], energy={"1202": 130.0})
        r0 = sim0.execute_action(SimAction("1202", "ultimate", ("1202",)))
        r6 = sim6.execute_action(SimAction("1202", "ultimate", ("1202",)))
        self.assertAlmostEqual(r0.energy_after["1202"], 55.0, places=4)
        self.assertAlmostEqual(r6.energy_after["1202"], 65.0, places=4)
        self.assertNotEqual(r0.energy_after["1202"], r6.energy_after["1202"])
        self.assertTrue(any(e.get("status") == "gated_by_eidolon" and e.get("eidolon_min") == 6 for e in r0.effect_log))
        self.assertFalse(any(e.get("status") == "gated_by_eidolon" for e in r6.effect_log))
        # E4: blessing additional damage factor 1.2 is gated by the same eidolon level (data-driven).
        sim_e4 = build(self.store, [account(self.store, "1202", speed=200.0, eidolon=4), account(self.store, "1003", speed=100.0)])
        sim_e4.execute_action(SimAction("1202", "skill", ("1003",)))
        sim_e4.execute_action(SimAction("1202", "wait"))
        sim_e4.execute_action(SimAction("training_v1", "enemy_action"))
        re4 = sim_e4.execute_action(SimAction("1003", "basic", ("training_v1",)))
        add_e4 = next(e for e in re4.effect_log if e.get("op") == "additional_damage")
        # same non-crit setup at E0 for ratio comparison
        sim_e0 = build(self.store, [account(self.store, "1202", speed=200.0, eidolon=0), account(self.store, "1003", speed=100.0)])
        sim_e0.execute_action(SimAction("1202", "skill", ("1003",)))
        sim_e0.execute_action(SimAction("1202", "wait"))
        sim_e0.execute_action(SimAction("training_v1", "enemy_action"))
        re0 = sim_e0.execute_action(SimAction("1003", "basic", ("training_v1",)))
        add_e0 = next(e for e in re0.effect_log if e.get("op") == "additional_damage")
        self.assertAlmostEqual(add_e4["damage"] / add_e0["damage"], 1.2, places=5)


    def test_condition_trace_hp_gate_and_burn_bonus_are_evaluated_per_event(self):
        sim = build(self.store, [account(self.store, "1003", speed=200.0)])
        r_full = sim.execute_action(SimAction("1003", "basic", ("training_v1",)))
        p_full = next(e["packet"] for e in r_full.effect_log if e.get("op") == "damage")
        self.assertAlmostEqual(p_full["crit_rate"], 0.65, places=6)  # account 50% + 道标 15% while HP>=80%
        sim2 = build(self.store, [account(self.store, "1003", speed=200.0)])
        sim2.state.units[0].hp = sim2.state.units[0].max_hp * 0.5
        r_low = sim2.execute_action(SimAction("1003", "basic", ("training_v1",)))
        p_low = next(e["packet"] for e in r_low.effect_log if e.get("op") == "damage")
        self.assertAlmostEqual(p_low["crit_rate"], 0.5, places=6)
        self.assertFalse(any(e.get("status_id") == "stat:crit_rate" for e in r_low.effect_log))
        # 灼热 only when target has burn status; conditional damage bonus goes through its own bonus area
        sim3 = build(self.store, [account(self.store, "1003", speed=200.0)])
        r_no = sim3.execute_action(SimAction("1003", "skill", ("training_v1",)))
        d_no = next(e["damage"] for e in r_no.effect_log if e.get("op") == "damage")
        sim4 = build(self.store, [account(self.store, "1003", speed=200.0)])
        sim4.state.enemies[0].statuses.append(StatusState("debuff:burn", "test", remaining=2, duration_unit="turn", tick_target_id="training_v1"))
        r_yes = sim4.execute_action(SimAction("1003", "skill", ("training_v1",)))
        d_yes = next(e["damage"] for e in r_yes.effect_log if e.get("op") == "damage")
        self.assertAlmostEqual(d_yes / d_no, 1.2, places=6)

    def test_trace_turn_start_energy_skill_speed_and_bronya_buffs_are_logged(self):
        ting = account(self.store, "1202", speed=120.0)
        sim = build(self.store, [ting])
        r = sim.execute_action(SimAction("1202", "skill", ("1202",)))
        self.assertTrue(any(e.get("op") == "energy_restore" and e.get("amount") == 5.0 for e in r.effect_log), "亨通: turn-start +5 energy")
        self.assertTrue(any(e.get("status_id") == "stat:speed_pct" and abs(e.get("magnitude", 0.0) - 0.2) < 1e-9 for e in r.effect_log), "驻晴: skill self speed +20%")
        bron = account(self.store, "1101", speed=200.0, crit_damage="100.0%")
        sim_b = build(self.store, [bron], energy={"1101": 120.0})
        self.assertTrue(any(st.status_id == "stat:damage_bonus" and abs(st.magnitude - 0.1) < 1e-9 for st in sim_b.state.units[0].statuses), "军势: battle-start all-ally damage aura")
        rb = sim_b.execute_action(SimAction("1101", "basic", ("training_v1",)))
        pb = next(e["packet"] for e in rb.effect_log if e.get("op") == "damage")
        self.assertAlmostEqual(pb["crit_rate"], 1.0, places=6, msg="号令: basic crit rate set to 100%")
        sim_b.state.units[0].energy = 120.0
        ru = sim_b.execute_action(SimAction("1101", "ultimate"))
        crit_status = next(e for e in ru.effect_log if e.get("op") == "status_applied" and e.get("status_id") == "stat:crit_damage")
        # test account sets ultimate level 10; data params at that level are (0.18, 0.18) for the CD formula.
        self.assertAlmostEqual(crit_status["magnitude"], 1.0 * 0.18 + 0.18, places=6)

    def test_himeko_ultimate_extra_energy_per_kill(self):
        sim = build(self.store, [account(self.store, "1003", speed=200.0)], energy={"1003": 120.0})
        e = sim.state.enemies[0]
        e.hp = 1.0
        r = sim.execute_action(SimAction("1003", "ultimate", ("training_v1",)))
        self.assertFalse(e.alive)
        self.assertTrue(any(x.get("op") == "energy_on_kill" for x in r.effect_log))
        self.assertAlmostEqual(r.energy_after["1003"], 10.0, places=6)  # 5 base ult energy + 5 on kill


    def test_bronya_e1_probability_branch_seed_reproducible_and_sp_legality(self):
        from hsrbot.solver.schema import RandomSpec
        # Try seeds to find one proc success and one failure; both must be reproducible.
        outcomes = {}
        for seed in range(1, 40):
            sim = build(self.store, [account(self.store, "1101", speed=200.0, eidolon=1), account(self.store, "1003", speed=100.0)], random_spec=RandomSpec(crit_model="expected", seed=seed))
            r = sim.execute_action(SimAction("1101", "skill", ("1003",)))
            proc = next((e for e in r.effect_log if e.get("op") == "proc"), None)
            self.assertIsNotNone(proc)
            self.assertEqual(proc["seed"], seed)
            # SP legality: skill cost was paid before the proc; refund cannot make SP exceed max.
            self.assertGreaterEqual(sim.state.skill_points, 0.0)
            self.assertLessEqual(sim.state.skill_points, sim.state.skill_points_max)
            outcomes.setdefault(bool(proc["success"]), (seed, proc["roll"], r.effect_log))
            if len(outcomes) == 2:
                break
        self.assertEqual(set(outcomes), {True, False})
        seed, roll, log = outcomes[True]
        sim2 = build(self.store, [account(self.store, "1101", speed=200.0, eidolon=1), account(self.store, "1003", speed=100.0)], random_spec=RandomSpec(crit_model="expected", seed=seed))
        r2 = sim2.execute_action(SimAction("1101", "skill", ("1003",)))
        p2 = next(e for e in r2.effect_log if e.get("op") == "proc")
        self.assertAlmostEqual(p2["roll"], roll)
        self.assertTrue(p2["success"])
        self.assertTrue(any(e.get("op") == "sp_restore" and e.get("amount") == 1.0 for e in r2.effect_log))
        # E0 must not trigger any eidolon-gated proc
        sim0 = build(self.store, [account(self.store, "1101", speed=200.0, eidolon=0), account(self.store, "1003", speed=100.0)], random_spec=RandomSpec(crit_model="expected", seed=seed))
        r0 = sim0.execute_action(SimAction("1101", "skill", ("1003",)))
        self.assertFalse(any(e.get("op") == "proc" for e in r0.effect_log))
        self.assertFalse(any(e.get("op") == "sp_restore" for e in r0.effect_log))


    def test_tingyun_e1_blessed_ally_ultimate_speed_buff_and_e2_kill_energy(self):
        # E1: blessed ally casts ultimate -> +20% speed for 1 turn on that ally.
        sim = build(self.store, [account(self.store, "1202", speed=200.0, eidolon=1), account(self.store, "1003", speed=100.0)], energy={"1003":120.0})
        sim.execute_action(SimAction("1202", "skill", ("1003",)))
        r_ult = sim.execute_action(SimAction("1003", "ultimate", ("training_v1",)))
        self.assertTrue(any(e.get("op") == "status_applied" and e.get("status_id") == "stat:speed_pct" and e.get("target_id") == "1003" for e in r_ult.effect_log))
        self.assertGreater(sim.state.units[1].speed, 100.0)
        # E2: blessed Himeko kills at low enemy HP -> +5 energy, limit 1 per Tingyun turn.
        sim2 = build(self.store, [account(self.store, "1202", speed=200.0, eidolon=1), account(self.store, "1003", speed=100.0)])
        sim2.execute_action(SimAction("1202", "skill", ("1003",)))
        sim2.execute_action(SimAction("1202", "wait"))
        sim2.execute_action(SimAction("training_v1", "enemy_action"))
        sim2.state.enemies[0].hp = 1.0
        r = sim2.execute_action(SimAction("1003", "basic", ("training_v1",)))
        self.assertFalse(sim2.state.enemies[0].alive)
        self.assertTrue(any(e.get("op") == "energy_restore" and e.get("target_id") == "1003" and abs(e.get("amount",0.0) - 5.0) < 1e-9 for e in r.effect_log))
        self.assertAlmostEqual(r.energy_after["1003"], 25.0, places=5)  # basic 20 + E2 5

    def test_bronya_lightcone_pending_next_ally_and_every_two_ults_sp(self):
        sim = build(self.store, [account(self.store, "1101", speed=200.0, light_cone={"name":"但战斗还未结束","rank":1,"level":80}), account(self.store, "1003", speed=100.0)])
        r_skill = sim.execute_action(SimAction("1101", "skill", ("1003",)))
        self.assertTrue(any(e.get("op") == "pending_next_ally_set" for e in r_skill.effect_log))
        # Bronya skill advances Himeko 100%, so the actual next queue action is Himeko's; pending must be consumed there.
        self.assertEqual(sim.next_actor().actor_id, "1003")
        self.assertIn("1101", sim.state.global_resources.get("pending_next_ally", {}))
        r_h = sim.execute_action(SimAction("1003", "basic", ("training_v1",)))
        self.assertTrue(any(e.get("op") == "pending_next_ally_consumed" and e.get("target_id") == "1003" for e in r_h.effect_log))
        dmg = next(e for e in r_h.effect_log if e.get("op") == "damage")
        self.assertGreaterEqual(dmg["packet"]["damage_bonus"], 0.3 - 1e-9)
        self.assertNotIn("pending_next_ally", sim.state.global_resources)
        # every 2 ults -> +1 SP
        sim2 = build(self.store, [account(self.store, "1101", speed=200.0, light_cone={"name":"但战斗还未结束","rank":1,"level":80})], energy={"1101":120.0})
        r1 = sim2.execute_action(SimAction("1101", "ultimate"))
        self.assertFalse(any(e.get("op") == "sp_restore" for e in r1.effect_log))
        sim2.state.units[0].energy = 120.0
        r2 = sim2.execute_action(SimAction("1101", "ultimate"))
        self.assertTrue(any(e.get("op") == "sp_restore" and e.get("amount") == 1.0 for e in r2.effect_log))
        self.assertAlmostEqual(sim2.state.skill_points, 4.0)


    def test_himeko_lightcone_enemy_count_attack_and_relic_2pc_4pc(self):
        hc={"name":"银河铁道之夜","rank":1,"level":80}; rel=[{"name":"毁烬焚骨的大公","count":4},{"name":"停转的萨尔索图","count":2}]
        sim1=build(self.store,[account(self.store,"1003",speed=200.0,light_cone=hc,relic_sets=rel)])
        from hsrbot.solver.state import EnemyState
        sim1.state.enemies.append(EnemyState(enemy_id="e2",name="副怪",hp=100000.0,max_hp=100000.0,defense=1000.0,level=80,resistances={"fire":0.0},weakness=["fire"],toughness=100.0,toughness_max=100.0,speed=100.0))
        r1=sim1.execute_action(SimAction("1003","basic",("training_v1",)))
        p1=next(e["packet"] for e in r1.effect_log if e.get("op")=="damage")
        sim2=build(self.store,[account(self.store,"1003",speed=200.0,light_cone=hc,relic_sets=rel)])
        # remove second enemy from sim1 after building attack count comparison by recomputing: use new one-enemy sim
        r2=sim2.execute_action(SimAction("1003","basic",("training_v1",)))
        p2=next(e["packet"] for e in r2.effect_log if e.get("op")=="damage")
        self.assertAlmostEqual(p1["attack_stat_value"]/p2["attack_stat_value"],1.6/1.3,places=6)
        # 2pc: follow-up packet gets +0.2 bonus in its own bonus area; basic does not.
        sim3=build(self.store,[account(self.store,"1003",speed=200.0,light_cone=hc,relic_sets=rel)])
        sim3.state.units[0].resources["himeko_charge"]=3.0
        r3=sim3.execute_action(SimAction("1003","basic",("training_v1",)))
        fu=next(e["packet"] for e in sim3.timeline[-1].effect_log if e.get("op")=="damage")
        self.assertAlmostEqual(fu["damage_bonus"]-p2["damage_bonus"],0.2,places=6)
        self.assertEqual(fu["tags"],["follow_up"])
        # 4pc: after follow-up granted one stack per hit; 9 hits cap at 8; buff enters snapshot/hash; expires after 3 turns.
        sim4=build(self.store,[account(self.store,"1003",speed=200.0,light_cone=hc,relic_sets=rel)])
        for i in range(8):
            sim4.state.enemies.append(EnemyState(enemy_id=f"e{i+2}",name="多目标",hp=100000.0,max_hp=100000.0,defense=1000.0,level=80,resistances={"fire":0.0},weakness=["fire"],toughness=100.0,toughness_max=100.0,speed=100.0))
        sim4.state.units[0].resources["himeko_charge"]=3.0
        r4=sim4.execute_action(SimAction("1003","basic",("training_v1",)))
        relic_st=next(s for s in sim4.state.units[0].statuses if s.status_id=="stat:attack_pct" and s.source_id=="relic:115")
        self.assertEqual(relic_st.stacks,8)
        self.assertEqual(relic_st.remaining,3.0)
        self.assertIn("stat:attack_pct",{s.status_id for s in sim4.state.units[0].statuses})
        self.assertNotEqual(r4.state_before_hash,r4.state_after_hash)
        for _ in range(3):
            sim4._finish_turn("1003")
        self.assertFalse(any(s.source_id=="relic:115" for s in sim4.state.units[0].statuses))


    def test_exact_slice_config_gate_has_empty_request_unmodeled_and_capability_gaps_allowed(self):
        from hsrbot.solver.slice_config import load_slice, validate_slice, probe_result
        from hsrbot.solver.schema import finalize_status, SearchInfo
        cfg=load_slice()
        self.assertEqual(len(cfg["characters"]),4)
        self.assertEqual(next(c for c in cfg["characters"] if c["id"]=="1101")["eidolon"],0)
        self.assertIn("1003101",next(c for c in cfg["characters"] if c["id"]=="1003")["disabled_traces"])
        self.assertEqual(validate_slice(cfg),[])
        r=probe_result(cfg)
        self.assertEqual(r.unmodeled_for_request,[])
        self.assertTrue(r.capability_gaps, "global P2 capability gaps should remain visible for UI")
        r.status="optimal"; r.search=SearchInfo(mode="exact", proven_optimal=True)
        self.assertEqual(finalize_status(r).status,"optimal", "capability_gaps alone must not block a valid exact slice")
        r.unmodeled_for_request=["some actually triggered unmodeled effect"]
        self.assertNotEqual(finalize_status(r).status,"optimal")
        self.assertEqual(finalize_status(r).status,"insufficient_info")


    def test_validate_slice_default_rejects_unexecuted_enabled_mechanics(self):
        import copy as _copy
        from hsrbot.solver.slice_config import load_slice, validate_slice, probe_result, activation_manifest
        cfg=load_slice()
        self.assertTrue(activation_manifest(cfg), "validator must output an activation manifest")
        # Tingyun E4/E6 are implemented and covered in the global report; on the exact slice enabling
        # them is gated by eidolon=2, but they must not be falsely labelled "unexecuted".
        ok=_copy.deepcopy(cfg); next(c for c in ok["characters"] if c["id"]=="1202")["eidolon"]=6
        self.assertTrue(any(e["ref"]=="E4" and e["status"]=="E" for e in activation_manifest(ok)))
        self.assertTrue(any(e["ref"]=="E6" and e["status"]=="E" for e in activation_manifest(ok)))
        # Bronya eidolon>0 enables proc → exact slice forbidden
        bad=_copy.deepcopy(cfg); next(c for c in bad["characters"] if c["id"]=="1101")["eidolon"]=1
        self.assertTrue(validate_slice(bad)); self.assertTrue(probe_result(bad).unmodeled_for_request)
        from hsrbot.solver.schema import finalize_status
        self.assertIn(finalize_status(probe_result(bad)).status, ("insufficient_info", "approx"))
        self.assertNotEqual(finalize_status(probe_result(bad)).status, "optimal")
        # enabling Himeko DoT trace must fail
        bad2=_copy.deepcopy(cfg); next(c for c in bad2["characters"] if c["id"]=="1003")["disabled_traces"]=[]
        self.assertTrue(validate_slice(bad2)); self.assertTrue(probe_result(bad2).unmodeled_for_request)
        # enabling Natasha E1 unexecuted eidolon must fail
        bad3=_copy.deepcopy(cfg); next(c for c in bad3["characters"] if c["id"]=="1105")["eidolon"]=1
        self.assertTrue(validate_slice(bad3)); self.assertTrue(probe_result(bad3).unmodeled_for_request)


if __name__ == "__main__":
    unittest.main()
