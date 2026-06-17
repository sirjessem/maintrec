"""Telemetry routes — telemetry monitoring hub, remote resets, and MRO reports."""

import os
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from config.db import get_db
from config.templates import templates
from models.asset import Asset
from models.case_model import Case
from models.resolution import Resolution
from models.symptom import Symptom
from models.knowledge_rule import KnowledgeRule
from services.telemetry import generate_telemetry, check_telemetry_alarms
from services.pattern_matching import analyze_case

router = APIRouter(prefix="/telemetry")


@router.get("", response_class=HTMLResponse)
async def telemetry_dashboard(request: Request, db: Session = Depends(get_db)):
    """Render the Live Telemetry & Alarm Hub dashboard."""
    assets = db.query(Asset).order_by(Asset.tag_name).all()
    # Find all open cases to display alongside live telemetry
    open_cases = db.query(Case).filter(Case.status.in_(["open", "in_progress"])).all()
    
    return templates.TemplateResponse(request, "telemetry.html", {
        "assets": assets,
        "open_cases": open_cases,
    })


@router.get("/api/metrics")
async def get_all_metrics(db: Session = Depends(get_db)):
    """Return JSON list of live telemetry metrics and alarms for all assets."""
    assets = db.query(Asset).order_by(Asset.tag_name).all()
    
    results = []
    for asset in assets:
        # Get open cases for this specific asset
        open_cases = (
            db.query(Case)
            .filter(Case.asset_id == asset.id, Case.status.in_(["open", "in_progress"]))
            .order_by(Case.reported_at.desc())
            .all()
        )
        
        metrics = generate_telemetry(asset, open_cases)
        alarms = check_telemetry_alarms(asset, metrics)
        
        # Link active case details if available
        active_case_info = None
        if open_cases:
            active_case_info = {
                "id": open_cases[0].id,
                "case_number": open_cases[0].case_number,
                "title": open_cases[0].title,
                "priority": open_cases[0].priority,
                "status": open_cases[0].status,
            }
            
        results.append({
            "asset_id": asset.id,
            "tag_name": asset.tag_name,
            "site_name": asset.site.name if asset.site else "Unknown",
            "asset_type": asset.asset_type.code if asset.asset_type else "Unknown",
            "metrics": metrics,
            "alarms": alarms,
            "active_case": active_case_info,
        })
        
    return JSONResponse(content={"assets": results})


@router.post("/api/reset/{case_id}")
async def execute_tele_reset(case_id: int, db: Session = Depends(get_db)):
    """Execute a remote over-the-air reset on the edge asset.

    Only soft faults can be remotely reset. Hard faults require physical MRO dispatch.
    """
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
        
    if case.status in ("resolved", "closed"):
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "Case is already resolved or closed."}
        )

    # Inspect symptoms to determine if there are any hard faults
    symptoms = db.query(Symptom).filter(Symptom.case_id == case_id).all()
    symptom_tags = {s.symptom_tag for s in symptoms if s.symptom_tag}
    
    # Define hard faults that CANNOT be remotely reset
    hard_fault_tags = {"vibration_high", "dc_arc_fault", "ground_fault_current", "ir_hotspot_detected", "cell_temp_elevated", "gas_detection_alert"}
    case_title_lower = case.title.lower() if case.title else ""
    
    is_hard_fault = any(tag in hard_fault_tags for tag in symptom_tags) or any(
        kw in case_title_lower for kw in ["gearbox", "bearing", "runaway", "fire", "hotspot", "arc", "ground fault"]
    )
    
    if is_hard_fault:
        return JSONResponse(
            status_code=400,
            content={
                "success": False, 
                "message": "OT Command Denied: Structural/physical damage risk detected. Automated reset safety interlock engaged. A field technician must be dispatched for manual repair."
            }
        )
        
    # Process remote reset
    now = datetime.now(timezone.utc)
    
    # Create Resolution log
    resolution = Resolution(
        case_id=case_id,
        resolution_text="Automated LRE FORCE OTA Tele-Reset executed. Cleared software fault logs, recalibrated sensors, and restarted edge controllers.",
        action_taken="remote_reset",
        parts_used="None (Remote OTA Reconfiguration)",
        technician_name="LRE FORCE Remote Command",
        resolved_at=now,
    )
    db.add(resolution)
    
    # Update Case status
    case.status = "resolved"
    case.resolved_at = now
    case.resolution_summary = resolution.resolution_text
    
    db.commit()
    
    return JSONResponse(
        content={
            "success": True,
            "message": f"OTA reset command completed successfully. Edge system rebooted. Alarms cleared for case {case.case_number}."
        }
    )


@router.get("/mro-report/{case_id}", response_class=HTMLResponse)
async def mro_field_report(request: Request, case_id: int, db: Session = Depends(get_db)):
    """Generate a high-fidelity MRO field dispatch checklist report.

    Details the Bill of Materials (BOM), required tools, and safety isolation protocols.
    """
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
        
    analysis = analyze_case(db, case.id)
    
    # Generate specialized MRO configurations based on the asset type and case title
    asset_type = case.asset.asset_type.code if case.asset and case.asset.asset_type else "unknown"
    case_title_lower = case.title.lower() if case.title else ""
    
    bom = []
    tools = []
    safety = []
    action_plan = []
    estimated_time = "2-4 Hours"

    if asset_type == "wind_turbine":
        safety = [
            "LOTO (Lockout/Tagout) on Main Shaft Rotor Brake and Nacelle Yaw System",
            "Engage high-speed shaft mechanical locking pin",
            "Verify fall protection harness integrity and deck attachment lines",
            "Check wind speed conditions (< 12 m/s required for nacelle entry)"
        ]
        if "gearbox" in case_title_lower or "bearing" in case_title_lower or "vibration" in case_title_lower:
            bom = [
                {"part_no": "SKF-22224-EAKW33", "desc": "Spherical Roller Bearing #2 (Main Gearbox Shaft)", "qty": 1},
                {"part_no": "MOBIL-SHC-320", "desc": "Mobil Gearbox Lubrication Oil", "qty": "60 Liters"},
                {"part_no": "FILT-GBX-500", "desc": "Hydraulic Oil Filtration Cartridge", "qty": 2},
                {"part_no": "SEAL-VITON-180", "desc": "Viton Shaft Seal Ring (180mm)", "qty": 1}
            ]
            tools = [
                "Hydraulic Bearing Puller Set (50-Ton capacity)",
                "Digital Vibration Alignment Laser System",
                "Heater Induction Coil (for bearing installation)",
                "Calibrated Torque Wrench (100-1000 Nm)"
            ]
            action_plan = [
                "Ascend to tower nacelle and execute LOTO protocols.",
                "Drain gearbox lubrication oil into a clean containment vessel.",
                "Mount hydraulic puller and extract damaged roller bearing.",
                "Heat new SKF bearing using induction heater to 110°C; press-fit onto shaft.",
                "Reinstall shaft seals, replace oil filters, and refill with Mobil SHC 320 oil.",
                "Align shaft using laser system; verify tolerances < 0.05 mm.",
                "Remove locks, boot turbine system, and perform vibration run-in test."
            ]
            estimated_time = "6-8 Hours"
        elif "generator" in case_title_lower or "overheating" in case_title_lower or "stator" in case_title_lower:
            bom = [
                {"part_no": "CONT-GT5-3500", "desc": "Continental Heavy-Duty Fan Belt (Generator Cooling)", "qty": 1},
                {"part_no": "HE-CLEAN-500", "desc": "Heat Exchanger Fin Degreaser Spray", "qty": "2 Cans"},
                {"part_no": "FILT-AIR-GEN", "desc": "Generator Air Intake Mesh Filter", "qty": 2}
            ]
            tools = [
                "Belt Tension Gauge (Sonic/Mechanical)",
                "Fluke Megohmmeter Insulation Tester (1000V rated)",
                "Compressed Air Spray Lance",
                "Infrared Thermal Camera"
            ]
            action_plan = [
                "Isolate turbine electrical breaker and ground the stator terminals.",
                "Remove generator cooling shroud cover.",
                "Inspect cooling fan belt for wear and replace with Continental GT5 belt.",
                "Clean heat exchanger cooling fins using degreaser spray and compressed air.",
                "Perform insulation resistance check (Megger test) on stator windings. Target > 100 MΩ.",
                "Reinstall shroud, clear LOTO, restart cooling fan, and verify cooling flow."
            ]
            estimated_time = "3-4 Hours"
        else:
            bom = [
                {"part_no": "YAW-ENC-A100", "desc": "Azimuth Angle Optical Encoder", "qty": 1},
                {"part_no": "GREASE-RETINAX-G", "desc": "Shell Retinax Heavy-Duty Gear Grease", "qty": "5 kg"}
            ]
            tools = [
                "Optical Alignment Calibrator",
                "Multimeter with Frequency/Duty Cycle mode",
                "High-Pressure Grease Gun"
            ]
            action_plan = [
                "Secure nacelle in fixed position. Ground yaw motor drives.",
                "Replace yaw azimuth position encoder.",
                "Calibrate encoder reference points to match turbine true North alignment.",
                "Apply Shell Retinax grease to yaw ring gear tooth surfaces.",
                "Perform test yaw rotations and verify encoder readings are within 0.1°."
            ]
            estimated_time = "2-3 Hours"

    elif asset_type in ("solar_inverter", "solar_panel_array"):
        safety = [
            "PPE: Arc Flash Category 2 Protective Suit & Rated Gloves (1000V DC)",
            "LOTO: Open DC Disconnect switches in PV Combiner box and AC side breaker",
            "Verify ZERO voltage on DC busbar using a calibrated voltmeter before touching components",
            "Ensure solar modules are isolated or shaded to prevent live PV generation"
        ]
        if "arc" in case_title_lower or "ground" in case_title_lower or "combiner" in case_title_lower:
            bom = [
                {"part_no": "MC4-CON-1000V", "desc": "Multicontact MC4 Cable Connectors (Male/Female)", "qty": 10},
                {"part_no": "FUSE-DC-30A", "desc": "Littelfuse DC String Fuses (30A, 1000V)", "qty": 4},
                {"part_no": "SPD-SOL-1000", "desc": "DC Surge Protection Device (1000V)", "qty": 1}
            ]
            tools = [
                "MC4 Crimping and Extraction Tool",
                "Megger Insulation Tester (PV isolation specific)",
                "Fluke 87V Digital Multimeter",
                "Infrared Thermal Camera"
            ]
            action_plan = [
                "Execute full electrical LOTO on affected PV string combiner.",
                "Use thermal camera to scan string connection boxes and locate hot/burnt terminals.",
                "Isolate faulty string, cut damaged MC4 connectors, crimp new MC4 terminals.",
                "Test insulation resistance of string conductors to ground. Minimum 2.0 MΩ required.",
                "Replace blown 30A fuses and DC Surge Protection Device if tripped.",
                "Close DC disconnect, measure operating string current, confirm balance."
            ]
            estimated_time = "2-3 Hours"
        else:
            bom = [
                {"part_no": "JINKO-TIGER-660", "desc": "Jinko Tiger Neo N-type 660W Bifacial Solar Module", "qty": 1},
                {"part_no": "CLAMP-MID-40", "desc": "Aluminum Mid-Clamp Assembly (40mm)", "qty": 4}
            ]
            tools = [
                "Torque Wrench with Hex socket (8mm)",
                "IV Curve Tracer (Solmetric SolSensor)",
                "Thermal Imaging Drone / Camera"
            ]
            action_plan = [
                "Locate defective panel flagged by LRE FORCE hotspot coordinates.",
                "Isolate string circuit at string inverter DC switch.",
                "Unbolt solar module mid-clamps and unplug MC4 jumper cables.",
                "Replace module with new Jinko 660W panel; secure clamps to 15 Nm torque.",
                "Plug MC4 connectors and perform IV curve trace to confirm cell power profile.",
                "Re-energize inverter string; verify power yield matching baseline."
            ]
            estimated_time = "1.5-2 Hours"

    elif asset_type in ("battery_rack", "battery_container"):
        safety = [
            "PPE: Arc Flash Category 3 Class 00 Insulated Gloves (500V DC)",
            "LOTO: Disconnect BESS DC contactor, trip AC breaker, lock BMS communications",
            "Verify gas sensor readings: Hydrogen < 4% LEL before entering enclosure",
            "Keep Class D fire extinguisher ready at the entrance"
        ]
        if "thermal" in case_title_lower or "temp" in case_title_lower or "gas" in case_title_lower:
            bom = [
                {"part_no": "TSL-MP-MOD-B", "desc": "Tesla Megapack LFP Battery Module Block B", "qty": 1},
                {"part_no": "COOL-LIP-3G", "desc": "Glycol Premix Coolant Fluid", "qty": "10 Liters"},
                {"part_no": "SENS-H2-BESS", "desc": "Hydrogen/CO Combustible Gas Sensor", "qty": 1}
            ]
            tools = [
                "Insulated Socket Wrench Extension Kit (1000V rated)",
                "Coolant Loop Leak Tester / Pressure Pump",
                "Handheld Gas Leak Sniffer",
                "BESS Service Diagnostics Laptop Interface"
            ]
            action_plan = [
                "Evacuate enclosure, monitor exhaust fan operation, verify gas level safety (< 100ppm).",
                "Apply full lockout on battery rack DC isolator. Verify zero current.",
                "Disconnect coolant hoses using drip-free couplings. Drain coolant loop.",
                "Unbolt electrical busbar connections using 1000V rated insulated wrenches.",
                "Use container lifter to slide out damaged Megapack module; insert new module.",
                "Reconnect busbar bolts to specified torque (18 Nm). Connect coolant hoses.",
                "Pressure test coolant loop at 1.5 bar for leaks. Refill with fresh coolant.",
                "Replace gas sensor. Boot BMS, verify cell communications and clear safety interlocks."
            ]
            estimated_time = "4-6 Hours"
        else:
            bom = [
                {"part_no": "BMS-CELL-BAL-A", "desc": "BMS Cell Balancer Interface Board", "qty": 1},
                {"part_no": "CONN-BMS-RIBBON", "desc": "BMS Ribbon Communication Cable (24-pin)", "qty": 1}
            ]
            tools = [
                "Electrostatic Discharge (ESD) Wrist Strap",
                "Precision Volt-Ohm Meter",
                "BMS Diagnostic Probe Tool"
            ]
            action_plan = [
                "Isolate battery rack control power circuit.",
                "Wear ESD strap. Remove BMS controller cover plate.",
                "Inspect cell balancer board for thermal discoloration or resistor damage.",
                "Replace cell balancer interface board and BMS ribbon ribbon cable.",
                "Verify ribbon connections. Power controller on. Run BMS self-check diagnostics.",
                "Trigger automated balancing calibration cycle to verify equal cell voltages."
            ]
            estimated_time = "2-3 Hours"

    return templates.TemplateResponse(request, "mro_report.html", {
        "case": case,
        "analysis": analysis,
        "bom": bom,
        "tools": tools,
        "safety": safety,
        "action_plan": action_plan,
        "estimated_time": estimated_time
    })
