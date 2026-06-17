#!/usr/bin/env python3
"""Seed script — populate MaintainRec with realistic demo data across wind/solar/battery."""

import sys
import os
from datetime import datetime, timedelta, timezone

# Ensure we run from project root dynamically
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.db import engine, SessionLocal, init_db
from models.site import Site
from models.manufacturer import Manufacturer
from models.asset_type import AssetType
from models.asset import Asset
from models.case_model import Case, generate_case_number
from models.symptom import Symptom
from models.resolution import Resolution
from models.knowledge_rule import KnowledgeRule

def seed():
    init_db()
    db = SessionLocal()
    try:
        # ── Manufacturers ──────────────────────────────
        mfgs = {}
        for name in ["Vestas", "Siemens Gamesa", "GE Vernova", "Enphase", "SMA Solar",
                      "Tesla", "Fluence", "LG Energy Solution"]:
            mfg = db.query(Manufacturer).filter(Manufacturer.name == name).first()
            if not mfg:
                mfg = Manufacturer(name=name)
                db.add(mfg)
        db.flush()
        for n in mfgs.keys():
            mfgs[n] = db.query(Manufacturer).filter(Manufacturer.name == n).first()

        # ── Asset Types ────────────────────────────────
        types = {}
        type_defs = [
            ("wind_turbine", "Wind Turbine", None),
            ("solar_inverter", "Solar Inverter", None),
            ("solar_panel_array", "Solar Panel Array", None),
            ("battery_rack", "Battery Rack", None),
            ("battery_container", "Battery Container", None),
        ]
        for code, name, mfg_id in type_defs:
            at = db.query(AssetType).filter(AssetType.code == code).first()
            if not at:
                at = AssetType(code=code, display_name=name)
                db.add(at)
        db.flush()
        for code, _, _ in type_defs:
            types[code] = db.query(AssetType).filter(AssetType.code == code).first()

        # ── Sites ──────────────────────────────────────
        sites_data = [
            ("Cedar Ridge Wind Farm", "Texas, USA"),
            ("North Sea Alpha", "Shetland, UK"),
            ("Solaris Desert Array", "Arizona, USA"),
            ("Green Valley Battery Park", "California, USA"),
        ]
        sites = {}
        for name, loc in sites_data:
            s = db.query(Site).filter(Site.name == name).first()
            if not s:
                s = Site(name=name, location=loc)
                db.add(s)
        db.flush()
        for name, _ in sites_data:
            sites[name] = db.query(Site).filter(Site.name == name).first()

        # ── Assets ─────────────────────────────────────
        assets_data = [
            # Wind
            ("Cedar Ridge Wind Farm", "wind_turbine", "Vestas", "V150-4.2MW", "WT-01", "SN-V150-001"),
            ("Cedar Ridge Wind Farm", "wind_turbine", "Vestas", "V150-4.2MW", "WT-02", "SN-V150-002"),
            ("Cedar Ridge Wind Farm", "wind_turbine", "Vestas", "V150-4.2MW", "WT-17", "SN-V150-017"),
            ("North Sea Alpha", "wind_turbine", "Siemens Gamesa", "SG-14-222 DD", "WT-A03", "SN-SG14-003"),
            # Solar
            ("Solaris Desert Array", "solar_inverter", "Enphase", "IQ8PLUS-M", "INV-A1", "SN-EP-IQ8-001"),
            ("Solaris Desert Array", "solar_inverter", "SMA Solar", "Sunny Tripower 5000", "INV-B7", "SN-SMA-TP-007"),
            ("Solaris Desert Array", "solar_panel_array", None, "Jinko Tiger Neo 660W", "ARRAY-C", "SN-JINKO-C01"),
            # Battery
            ("Green Valley Battery Park", "battery_rack", "Tesla", "Megapack", "BR-01", "SN-TM-001"),
            ("Green Valley Battery Park", "battery_container", "Fluence", "FBE-5620", "BC-02", "SN-FL-002"),
            ("Green Valley Battery Park", "battery_rack", "LG Energy Solution", "RESU Prime", "BR-10", "SN-LG-010"),
        ]
        assets = {}
        for site_name, at_code, mfg_name, model, tag, serial in assets_data:
            existing = db.query(Asset).filter(Asset.tag_name == tag).first()
            if not existing:
                site = sites[site_name]
                at = types[at_code]
                mfg = db.query(Manufacturer).filter(Manufacturer.name == mfg_name).first() if mfg_name else None
                a = Asset(
                    site_id=site.id, asset_type_id=at.id, manufacturer_id=mfg.id if mfg else None,
                    serial_number=serial, tag_name=tag,
                    attributes={"model": model, "rated_power_kw": {"Vestas": 4200, "Siemens Gamesa": 13700, "Enphase": 380}.get(mfg_name or "", 500)},
                )
                db.add(a)
        db.flush()
        for _, _, _, _, tag, _ in assets_data:
            assets[tag] = db.query(Asset).filter(Asset.tag_name == tag).first()

        # ── Knowledge Rules ────────────────────────────
        rules_data = [
            ("WR-GBOX-001", types["wind_turbine"].id, "Gearbox Bearing Degradation",
             ["vibration_high", "oil_temp_elevated", "metal_particles_in_oil"], 90,
             ["Schedule gearbox oil analysis", "Perform vibration spectrum analysis on bearing positions",
              "Plan gearbox replacement if outer race defect confirmed"],
             "Typical progression: elevated vibration at bearing defect frequency → metal particles in oil → catastrophic failure within 200-500 operating hours"),

            ("WR-GEN-001", types["wind_turbine"].id, "Generator Overheating — Stator Winding",
             ["generator_temp_high", "insulation_resistance_low", "unbalanced_current"], 85,
             ["Check cooling system flow and fan operation", "Measure winding resistance phase-to-phase",
              "Perform insulation resistance test (megger)"],
             "Usually caused by degraded cooling or partial winding short. Insulation drop below 1MΩ requires immediate shutdown"),

            ("WR-INV-001", types["solar_inverter"].id, "Inverter DC Arc Fault Detection",
             ["dc_arc_fault", "ground_fault_current", "string_current_imbalance"], 88,
             ["Isolate affected string and inspect PV connectors", "Check for degraded MC4 connectors or rodent damage",
              "Verify grounding continuity on affected array section"],
             "Arc faults typically originate at damaged DC connectors. Thermal imaging under load identifies hot spots"),

            ("WR-SOL-001", types["solar_panel_array"].id, "Solar Panel Hotspot / Cell Degradation",
             ["ir_hotspot_detected", "power_output_low", "iv_curve_anomaly"], 82,
             ["Perform infrared thermal scan of affected array", "Check for soiling, shading, or PID degradation",
              "Replace modules with hotspot temperatures >60°C above ambient"],
             "Hotspots accelerate cell degradation. Potassium-induced PID causes progressive power loss across strings"),

            ("WR-BMS-001", types["battery_rack"].id, "BMS Cell Voltage Imbalance",
             ["cell_voltage_imbalance", "soh_degradation", "charge_current_limit"], 87,
             ["Run cell balancing cycle at C/20 rate", "Identify and isolate outlier cells (delta >50mV)",
              "Schedule module replacement if imbalance persists after 3 balancing cycles"],
             "Cell imbalance degrades usable capacity. Root causes: manufacturing tolerance drift, thermal cycling damage, or BMS sampling error"),

            ("WR-THERM-001", None, "Thermal Runaway Warning — Battery System",
             ["cell_temp_elevated", "gas_detection_alert", "voltage_sag_under_load"], 95,
             ["IMMEDIATE: Activate fire suppression system", "Evacuate area if H2 gas detected",
              "Isolate affected rack from BMS communication bus", "Contact battery manufacturer technical support"],
             "CRITICAL: Thermal runaway can propagate between cells within minutes. Do NOT attempt manual intervention once gas detection triggers"),

            ("WR-YAW-001", types["wind_turbine"].id, "Yaw System Misalignment",
             ["yaw_position_error", "nacelle_vibration", "generator_current_ripple"], 78,
             ["Calibrate yaw encoder and verify azimuth reference", "Inspect yaw bearing grease condition",
              "Check yaw drive motor current draw for binding"],
             "Yaw misalignment >3° causes uneven blade loading and tower fatigue. Usually resolves with recalibration"),

            ("WR-GEN-002", None, "Grid Code Compliance — Frequency Response Fault",
             ["grid_freq_deviation", "reactive_power_trip", "low_voltage_ride_through_fault"], 75,
             ["Verify inverter/grid-forming controller settings match latest grid code", "Check power quality analyzer logs for actual grid conditions",
              "Coordinate with grid operator on event timeline"],
             "Common after grid disturbances. May require firmware update to meet new frequency response requirements"),
        ]
        for rc, at_id, fm, tags, conf, actions, pattern in rules_data:
            if not db.query(KnowledgeRule).filter(KnowledgeRule.rule_code == rc).first():
                db.add(KnowledgeRule(
                    rule_code=rc, failure_mode=fm, asset_type_id=at_id,
                    symptom_tags=tags, confidence_score=conf,
                    recommended_actions=actions, resolution_pattern=pattern,
                    is_active=True, created_by="System Seed",
                ))

        db.flush()

        # ── Cases with Symptoms + Resolutions ──────────
        cases_data = [
            {
                "asset_tag": "WT-01", "title": "Gearbox vibration alarm — high severity",
                "priority": "high", "status": "resolved",
                "description": "SCADA alarm: gearbox vibration exceeded threshold on drive shaft bearing position. Trend shows 3-week gradual increase from 4.2 to 8.7 mm/s RMS.",
                "symptoms": [
                    ("Gearbox vibration 8.7 mm/s RMS at bearing #2", "vibration_high", "severe"),
                    ("Oil temperature 72°C (normal max 65°C)", "oil_temp_elevated", "moderate"),
                    ("Metal particles detected in oil sample — ferrous", "metal_particles_in_oil", "severe"),
                ],
                "resolution": ("Replaced gearbox bearing #2 (outer race). Oil change performed. Post-repair vibration: 3.1 mm/s RMS.", "component_replaced", "SKF 22224 EAKW33 bearing, Mobil Gearbox Oil 60L"),
                "reported_days_ago": 45,
            },
            {
                "asset_tag": "WT-02", "title": "Generator stator overheating alarm",
                "priority": "critical", "status": "resolved",
                "description": "Generator winding temperature reached 185°C (alarm threshold 160°C). Turbine auto-depowered to 30% rating.",
                "symptoms": [
                    ("Stator winding temp 185°C phase B", "generator_temp_high", "severe"),
                    ("Insulation resistance dropped to 0.8 MΩ", "insulation_resistance_low", "severe"),
                    ("Phase current imbalance 12%", "unbalanced_current", "moderate"),
                ],
                "resolution": ("Replaced generator cooling fan belt and cleaned heat exchanger fins. Root cause: degraded belt + dust accumulation reducing cooling efficiency by ~40%.", "calibration", "Continental GT5 belt, HVAC cleaning service"),
                "reported_days_ago": 30,
            },
            {
                "asset_tag": "WT-A03", "title": "Yaw system position error increasing",
                "priority": "medium", "status": "resolved",
                "description": "Yaw encoder showing progressive drift. Turbine misaligned by 5° from wind direction over past 2 weeks.",
                "symptoms": [
                    ("Yaw position error 5.2° from anemometer reference", "yaw_position_error", "moderate"),
                    ("Increased nacelle vibration at low wind speeds", "nacelle_vibration", "minor"),
                ],
                "resolution": ("Re-calibrated yaw encoder and re-greased yaw bearing. Error reduced to 0.3°.", "calibration", "Shell Retinax GX-2 grease 5kg"),
                "reported_days_ago": 60,
            },
            {
                "asset_tag": "INV-A1", "title": "DC arc fault on string 7",
                "priority": "high", "status": "resolved",
                "description": "Inverter tripped on DC arc fault detection. String 7 showing intermittent high-frequency noise on DC bus.",
                "symptoms": [
                    ("DC arc fault detected — string 7", "dc_arc_fault", "severe"),
                    ("Ground fault current 15mA (threshold 10mA)", "ground_fault_current", "moderate"),
                    ("String 7 current 2.3A vs array average 6.1A", "string_current_imbalance", "moderate"),
                ],
                "resolution": ("Replaced 3 degraded MC4 connectors on string 7 panels 12-14. Thermal imaging confirmed hot spots at connector interfaces.", "component_replaced", "Stäubli MC4 connector kit x3"),
                "reported_days_ago": 20,
            },
            {
                "asset_tag": "ARRAY-C", "title": "Reduced output — suspected hotspot degradation",
                "priority": "medium", "status": "open",
                "description": "Array C producing 18% below expected yield. IV curve test shows anomaly on strings 3-5.",
                "symptoms": [
                    ("IR scan: 4 panels >65°C above ambient", "ir_hotspot_detected", "moderate"),
                    ("Power output 2.1 MW vs expected 2.55 MW", "power_output_low", "moderate"),
                    ("IV curve shows kink point at Voc-2V on string 3", "iv_curve_anomaly", "moderate"),
                ],
                "resolution": None,
                "reported_days_ago": 3,
            },
            {
                "asset_tag": "BR-01", "title": "BMS cell voltage imbalance — rack 01",
                "priority": "high", "status": "resolved",
                "description": "Cell voltage spread exceeded 80mV threshold during equalization cycle. Module B showing lowest pack voltage.",
                "symptoms": [
                    ("Max cell voltage delta 92mV in module B", "cell_voltage_imbalance", "severe"),
                    ("SOH estimate dropped from 94% to 89%", "soh_degradation", "moderate"),
                    ("Charge current limited to 0.3C by BMS", "charge_current_limit", "moderate"),
                ],
                "resolution": ("Performed 3 deep balancing cycles at C/20 rate over 72 hours. Delta reduced to 35mV. Identified 2 outlier cells in module B string 4.", "calibration", None),
                "reported_days_ago": 15,
            },
            {
                "asset_tag": "BR-10", "title": "Cell temperature elevation — thermal event investigation",
                "priority": "critical", "status": "open",
                "description": "Multiple cells in rack 10 showing elevated temperatures (48°C ambient, 72°C cell). H2 sensor nominal but trending up.",
                "symptoms": [
                    ("Cell temp 72°C at 48°C ambient — delta 24°C", "cell_temp_elevated", "severe"),
                    ("H2 sensor reading 12 ppm (action threshold 50 ppm)", "gas_detection_alert", "moderate"),
                    ("Voltage sag 3.1V under 50A load (expected 3.6V)", "voltage_sag_under_load", "severe"),
                ],
                "resolution": None,
                "reported_days_ago": 1,
            },
            {
                "asset_tag": "WT-17", "title": "Grid frequency response fault — LVRT trip",
                "priority": "high", "status": "in_progress",
                "description": "Turbine tripped during grid disturbance event. Low voltage ride-through did not engage per grid code requirements.",
                "symptoms": [
                    ("Grid frequency deviation +0.8 Hz from nominal", "grid_freq_deviation", "moderate"),
                    ("Reactive power support did not activate within 2 cycles", "reactive_power_trip", "severe"),
                    ("LVRT fault logged — voltage dipped to 0.15 pu for 400ms", "low_voltage_ride_through_fault", "severe"),
                ],
                "resolution": None,
                "reported_days_ago": 5,
            },
        ]

        now = datetime.now(timezone.utc)
        for cd in cases_data:
            asset = assets.get(cd["asset_tag"])
            if not asset:
                continue
            # Check if case already exists (by title for idempotency)
            existing = db.query(Case).filter(Case.title == cd["title"]).first()
            if existing:
                continue

            reported_at = now - timedelta(days=cd["reported_days_ago"])
            resolved_at = None
            if cd["status"] in ("resolved", "closed"):
                resolved_at = reported_at + timedelta(hours=round(24 + cd["reported_days_ago"] * 0.5))

            cn = generate_case_number(db)
            case = Case(
                case_number=cn, asset_id=asset.id, title=cd["title"],
                description=cd["description"], status=cd["status"], priority=cd["priority"],
                reported_by="SCADA System", reported_at=reported_at, resolved_at=resolved_at,
                resolution_summary=cd["resolution"][0] if cd["resolution"] else None,
            )
            db.add(case)
            db.flush()

            for stxt, stag, sev in cd["symptoms"]:
                db.add(Symptom(case_id=case.id, symptom_text=stxt, symptom_tag=stag, severity=sev, logged_at=reported_at))

            if cd["resolution"]:
                rtxt, action, parts = cd["resolution"]
                db.add(Resolution(
                    case_id=case.id, resolution_text=rtxt, action_taken=action,
                    parts_used=parts, technician_name="Field Tech — Auto-seeded", resolved_at=resolved_at or now,
                ))

        db.commit()
        print(f"Seed complete: {db.query(Site).count()} sites, {db.query(Asset).count()} assets, "
              f"{db.query(Case).count()} cases, {db.query(KnowledgeRule).count()} knowledge rules.")
    except Exception as e:
        db.rollback()
        print(f"Seed error: {e}", file=sys.stderr)
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed()
