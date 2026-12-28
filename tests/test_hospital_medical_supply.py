from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
EMS = (ROOT / "scripts" / "systems" / "ems_hospital.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")


class HospitalMedicalSupplyTests(unittest.TestCase):
    def test_stockroom_interaction_calls_real_issue_handler(self):
        self.assertIn('"medical_store", "pharmacy":', MAIN)
        self.assertIn('open_world_medical_stockroom', MAIN)

    def test_offline_issue_requires_ems_membership_and_active_duty(self):
        self.assertIn('not in ["EMS", "Medical"]', MAIN)
        self.assertIn('not bool(ems_hospital.get("on_duty"))', MAIN)
        self.assertIn('str(ems_hospital.get("current_rank")) == "مواطن"', MAIN)

    def test_offline_issue_is_limited_to_one_per_day_and_saved(self):
        self.assertIn('GameCore.add_inventory_item("medical_kit", 1)', MAIN)
        self.assertIn('GameCore.profile["medical_supply_issue_day"] = today', MAIN)
        self.assertIn('GameCore.profile["medical_supply_issued_today"] = true', MAIN)
        self.assertIn('GameCore.save_local()', MAIN)

    def test_online_store_uses_authoritative_server_issuance(self):
        handler_start = MAIN.index("func _issue_hospital_medical_supply() -> void:")
        handler_end = MAIN.index("\nfunc _use_hospital_elevator()", handler_start)
        handler = MAIN[handler_start:handler_end]
        online_branch = handler[:handler.index('if str(GameCore.profile.get("faction"')]
        self.assertIn('open_world_medical_stockroom', MAIN)
        self.assertIn('func fetch_medical_stockroom() -> Error:', API)
        self.assertIn('"/medical/stockroom"', API)
        self.assertIn('func collect_medical_stockroom_item(item_id: String) -> Error:', API)

    def test_server_enforces_ems_duty_and_daily_allowance(self):
        self.assertIn('UniqueConstraint("account_id", "issue_day", name="uq_ems_medical_supply_daily")', BACKEND)
        self.assertIn('@app.post("/medical/supplies/issue")', BACKEND)
        self.assertIn("def issue_ems_medical_supply(account: Account = Depends(current_account), db: Session = Depends(serialized_write_db_dep)):", BACKEND)
        self.assertIn('member.faction_id != "ems" or member.rank < 1 or not member.on_duty', BACKEND)
        self.assertIn('Daily medical supply allowance already issued', BACKEND)
        self.assertIn('action_key="ems.medical_supply_issue"', BACKEND)
        self.assertIn("from sqlalchemy.exc import IntegrityError", BACKEND)
        self.assertIn("except IntegrityError:", BACKEND)
        self.assertIn("db.rollback()", BACKEND)

    def test_medical_kit_must_be_consumed_before_treatment_bonus(self):
        use_start = EMS.index("func _use_kit() -> void:")
        use_end = EMS.index("\nfunc _load_patient()", use_start)
        use_kit = EMS[use_start:use_end]
        consume_local = use_kit.index('GameCore.use_inventory_item("medical_kit", 1)')
        health_bonus = use_kit.index("patient_hp = mini(100,patient_hp+22)")
        self.assertLess(consume_local, health_bonus)
        self.assertIn('ApiClient.treat_rp_emergency_patient(int(active_call.get("id",0)), "medical_kit")', use_kit)
        self.assertIn('["first_aid", "stabilize", "revive", "medical_kit", "hospital_treatment"].has(treatment)', API)
        self.assertIn('["enroute", "on_scene", "transporting", "resolved", "cancelled"].has(status)', API)
        self.assertIn('"on_scene": "transporting", "transporting": "resolved"', BACKEND)
        self.assertIn("Both EMS responder and patient must be inside the hospital for handoff", BACKEND)
        self.assertIn("def _rp_fresh_player_state(db: Session, account_id: int) -> PlayerState:", BACKEND)
        self.assertIn("def _rp_inside_hospital(state: PlayerState) -> bool:", BACKEND)
        self.assertIn("patient_state = _rp_fresh_player_state(db, row.caller_id)", BACKEND)
        self.assertIn("Both EMS responder and patient must be inside the hospital for handoff", BACKEND)

    def test_online_mission_reward_waits_for_server_confirmation(self):
        complete_start = EMS.index("func _complete_mission() -> void:")
        finalize_start = EMS.index("func _finalize_mission_completion() -> void:")
        examine_start = EMS.index("\nfunc _examine()", finalize_start)
        complete = EMS[complete_start:finalize_start]
        finalize = EMS[finalize_start:examine_start]
        self.assertIn('pending_incident_status = "resolved"', complete)
        self.assertIn("_finalize_mission_completion()", complete)
        self.assertNotIn("wages += reward", complete)
        self.assertIn("wages += reward", finalize)
        result_start = EMS.index('elif operation == "rp_emergency_status":')
        result_end = EMS.index('elif operation == "rp_emergency_treat":', result_start)
        result_handler = EMS[result_start:result_end]
        self.assertIn('if success:', result_handler)
        self.assertIn('"resolved":', result_handler)
        self.assertIn('_finalize_mission_completion()', result_handler)
        self.assertIn('لم تُعتمد الخطوة أو مكافأتها', result_handler)

    def test_online_treatment_does_not_change_health_before_server_response(self):
        start = EMS.index("func _first_aid() -> void:")
        end = EMS.index("\nfunc _use_kit()", start)
        first_aid = EMS[start:end]
        self.assertLess(first_aid.index('if bool(active_call.get("online",false)):'),
                        first_aid.index("patient_hp = mini(100,patient_hp+28)"))
        self.assertIn('elif operation == "rp_emergency_treat":', EMS)
        self.assertIn('patient_hp = int(payload.get("health_after",patient_hp))', EMS)
        self.assertIn("var treatment_request_pending := false", EMS)
        self.assertIn("if treatment_request_pending: _notice", EMS)
        self.assertIn("treatment_request_pending = false", EMS)

    def test_online_transport_and_arrival_wait_for_server_ack(self):
        assess_start = EMS.index("func _assess() -> void:")
        load_start = EMS.index("func _load_patient() -> void:")
        complete_start = EMS.index("func _complete_mission() -> void:")
        assess = EMS[assess_start:load_start]
        load = EMS[load_start:complete_start]
        self.assertIn('pending_incident_status = "on_scene"', assess)
        self.assertIn('pending_incident_status = "transporting"', load)
        self.assertLess(load.index('pending_incident_status = "transporting"'),
                        load.index('mission_stage = "transport"'))
        self.assertIn('pending_incident_status = "enroute"', EMS)
        self.assertIn('str(active_call.get("status","")) == "accepted"', EMS)
        self.assertIn('إعادة محاولة اعتماد توجه وحدة الإسعاف', EMS)

    def test_hospital_treatment_accepts_the_real_interior(self):
        start = EMS.index("func _treat_hospital() -> void:")
        end = EMS.index("\nfunc _set_call_marker", start)
        treatment = EMS[start:end]
        self.assertIn("if not _at_hospital():", treatment)
        self.assertNotIn("distance_to(HOSPITAL)", treatment)

    def test_online_incident_closes_only_after_hospital_handoff(self):
        load_start = EMS.index("func _load_patient() -> void:")
        load_end = EMS.index("\nfunc _complete_mission()", load_start)
        complete_start = EMS.index("func _complete_mission() -> void:")
        complete_end = EMS.index("\nfunc _examine()", complete_start)
        load_patient = EMS[load_start:load_end]
        complete_mission = EMS[complete_start:complete_end]
        self.assertNotIn('"resolved"', load_patient)
        self.assertIn('ApiClient.update_rp_emergency_incident(int(active_call.get("id",0)), "resolved"', complete_mission)
        self.assertIn('["enroute", "on_scene", "transporting", "resolved"]', EMS)
        self.assertLess(complete_mission.index("if not _at_hospital():"), complete_mission.index('"resolved"'))


    def test_emergency_call_requires_login_and_server_assigned_incident_id(self):
        start = EMS.index("func _request_help() -> void:")
        end = EMS.index("\\nfunc _apply_job()", start)
        request = EMS[start:end]
        self.assertIn("if ApiClient.access_token.is_empty():", request)
        self.assertIn('"id":0', request)
        self.assertIn('"status":"creating"', request)
        self.assertIn('"create_pending":true', request)
        self.assertNotIn('Time.get_unix_time_from_system() * 1000', request)
        self.assertIn('active_call["id"] = online_dispatch_id', EMS)
        self.assertIn('active_call["create_pending"] = false', EMS)

    def test_failed_incident_creation_cannot_leave_a_fake_local_call(self):
        start = EMS.index('elif operation == "rp_emergency_create":')
        end = EMS.index('elif operation == "rp_emergency_list":', start)
        handler = EMS[start:end]
        self.assertIn("if success:", handler)
        self.assertIn("active_call.clear()", handler)
        self.assertIn('active_call["status"] = str(incident.get("status","open"))', handler)
        self.assertIn('not bool(active_call.get("create_pending",false))', handler)


    def test_hospital_treatment_requires_server_approval_and_patient_presence(self):
        start = BACKEND.index('class RpMedicalCareIn(BaseModel):')
        end = BACKEND.index('@app.get("/rp/emergency/incidents/{incident_id}/history")', start)
        endpoint = BACKEND[start:end]
        self.assertIn('hospital_treatment', endpoint)
        self.assertIn('Depends(serialized_write_db_dep)', endpoint)
        self.assertIn('row.status != "resolved"', endpoint)
        self.assertIn('Both medic and patient must be inside the hospital', endpoint)
        self.assertIn('patient = db.get(MedicalState, row.caller_id)', endpoint)
        self.assertIn('Patient medical state is not initialized', endpoint)
        self.assertIn('patient.health = 100', endpoint)
        self.assertIn('RpMedicalCareLog(', endpoint)

    def test_hospital_treatment_ui_waits_for_server_response(self):
        start = EMS.index("func _treat_hospital() -> void:")
        end = EMS.index("\\n\\nfunc _set_call_marker", start)
        treatment = EMS[start:end]
        self.assertIn('ApiClient.treat_rp_emergency_patient(int(active_call.get("id",0)), "hospital_treatment")', treatment)
        self.assertNotIn('patient_hp = 100', treatment)
        self.assertIn('treatment_request_pending = true', treatment)
        self.assertIn('str(payload.get("treatment","")) == "hospital_treatment"', EMS)
        self.assertIn('patient_hp = int(payload.get("health_after",patient_hp))', EMS)
        self.assertIn('"hospital_treatment"].has(treatment)', API)

    def test_online_field_treatments_consume_matching_rank_gated_ems_supplies(self):
        start = BACKEND.index("required_supply = {", BACKEND.index("def rp_treat_emergency_patient"))
        end = BACKEND.index("previous_treatment =", start)
        supply_gate = BACKEND[start:end]
        self.assertIn('"first_aid": ("bandage", 1)', supply_gate)
        self.assertIn('"stabilize": ("treatment_bag", 4)', supply_gate)
        self.assertIn('"revive": ("blood_bag", 3)', supply_gate)
        self.assertIn('"medical_kit": ("medical_kit", 2)', supply_gate)
        self.assertIn("PlayerItem.account_id == account.id", supply_gate)
        self.assertIn("with_for_update()", supply_gate)
        endpoint_start = BACKEND.index("def rp_treat_emergency_patient")
        endpoint_end = BACKEND.index('@app.get("/rp/emergency/incidents/{incident_id}/history")', endpoint_start)
        endpoint = BACKEND[endpoint_start:endpoint_end]
        self.assertIn("RpEmergencyIncident.id == incident_id).with_for_update()", endpoint)
        self.assertIn("MedicalState.account_id == row.caller_id).with_for_update()", endpoint)
        treatment_start = BACKEND.index('if data.treatment == "hospital_treatment":', end)
        treatment_end = BACKEND.index('patient.updated_at = datetime.now(timezone.utc)', treatment_start)
        treatment = BACKEND[treatment_start:treatment_end]
        self.assertIn("supply_item.quantity -= 1", treatment)
        self.assertIn("db.delete(supply_item)", treatment)

    def test_offline_first_aid_consumes_bandage_before_health_change(self):
        start = EMS.index("func _first_aid() -> void:")
        end = EMS.index("\\nfunc _use_kit()", start)
        first_aid = EMS[start:end]
        consume = first_aid.index('GameCore.use_inventory_item("bandage", 1)')
        heal = first_aid.index("patient_hp = mini(100,patient_hp+20)")
        self.assertLess(consume, heal)
        self.assertIn("لا توجد ضمادات كافية", first_aid)

    def test_stabilization_and_resuscitation_are_available_as_server_verified_actions(self):
        self.assertIn('_button(box, "تثبيت مصاب فاقد الوعي — حقيبة علاج", _stabilize_patient)', EMS)
        self.assertIn('_button(box, "إنعاش مصاب فاقد الوعي — كيس دم", _revive_patient)', EMS)
        start = EMS.index("func _request_ranked_field_treatment(")
        end = EMS.index("\\nfunc _load_patient()", start)
        action = EMS[start:end]
        self.assertIn("RANKS.find(current_rank) + 1 < minimum_rank", action)
        self.assertIn('not bool(active_call.get("online", false))', action)
        self.assertIn('ApiClient.treat_rp_emergency_patient(int(active_call.get("id", 0)), treatment)', action)
        self.assertIn('treatment_request_pending = true', action)
        self.assertIn('"stabilize"', API)
        self.assertIn('"revive"', API)

    def test_operating_theatre_requires_on_duty_ems_rank_four(self):
        zone_start = MAIN.index('if action in ["ambulance_bay", "medical_store", "medical_dispatch", "pharmacy", "surgery", "admin"]:')
        zone_end = MAIN.index('INTERACTION_ZONE_CATALOG.make_custom_zone', zone_start)
        access_rules = MAIN[zone_start:zone_end]
        self.assertIn('elif action == "surgery":', access_rules)
        self.assertIn('minimum_rank = 4', access_rules)
        self.assertIn('permission_key = "ems_ambulance" if action == "ambulance_bay" else "ems_duty"', access_rules)

if __name__ == "__main__":
    unittest.main()
