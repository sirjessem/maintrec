"""Telemetry service — simulates real-time IoT/SCADA sensor data for assets.

Generates fluctuating normal metrics or anomalous readings depending on whether
the asset has open maintenance cases.
"""

import math
import time
from datetime import datetime, timezone
from sqlalchemy import select
from models.asset import Asset
from models.case_model import Case
from models.symptom import Symptom


def get_current_time_factor() -> float:
    """Returns a slowly fluctuating float based on the current epoch time."""
    return time.time()


def generate_telemetry(asset: Asset, open_cases: list[Case]) -> dict:
    """Generate mock real-time telemetry metrics for an asset.

    If the asset has open cases, we simulate anomalous metrics matching the case's
    symptom profile. Otherwise, we simulate normal, healthy fluctuating data.
    """
    t = get_current_time_factor()
    asset_type = asset.asset_type.code if asset.asset_type else "wind_turbine"
    
    # Check if there are active cases for this asset
    active_case = open_cases[0] if open_cases else None
    case_title = active_case.title.lower() if active_case and active_case.title else ""
    case_desc = active_case.description.lower() if active_case and active_case.description else ""
    
    # Gather symptom tags
    symptom_tags = set()
    if active_case:
        for sym in active_case.symptoms:
            if sym.symptom_tag:
                symptom_tags.add(sym.symptom_tag)

    metrics = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "status": "Healthy",
        "asset_tag": asset.tag_name,
        "asset_type": asset_type,
    }

    if asset_type == "wind_turbine":
        # Base healthy values
        wind_speed = 11.2 + math.sin(t / 10) * 2.5
        rotor_speed = 12.1 + math.sin(t / 12) * 1.8
        active_power = 2450.0 + math.sin(t / 8) * 350.0
        vibration = 1.8 + math.cos(t / 15) * 0.3
        oil_temp = 54.5 + math.sin(t / 20) * 2.0
        gen_temp = 82.0 + math.sin(t / 25) * 4.5
        yaw_error = 0.6 + math.cos(t / 30) * 0.4
        oil_debris = "Clear"

        # Apply anomaly values if an active case is open
        if active_case:
            metrics["status"] = "Warning"
            if "vibration_high" in symptom_tags or "gearbox" in case_title or "bearing" in case_title:
                vibration = 8.6 + math.sin(t / 5) * 0.3
                oil_temp = 73.2 + math.sin(t / 10) * 1.5
                oil_debris = "Debris Detected"
                metrics["status"] = "Critical"
            elif "generator_temp_high" in symptom_tags or "overheating" in case_title or "stator" in case_title:
                gen_temp = 184.5 + math.sin(t / 5) * 2.5
                active_power = 735.0 + math.sin(t / 10) * 50.0  # de-rated to 30%
                metrics["status"] = "Critical"
            elif "yaw_position_error" in symptom_tags or "yaw" in case_title:
                yaw_error = 5.4 + math.cos(t / 5) * 0.3
                vibration = 3.2 + math.sin(t / 10) * 0.5
                metrics["status"] = "Warning"

        metrics.update({
            "wind_speed_ms": round(max(0.0, wind_speed), 1),
            "rotor_speed_rpm": round(max(0.0, rotor_speed), 1),
            "active_power_kw": round(max(0.0, active_power), 1),
            "vibration_bearing_mms": round(max(0.0, vibration), 2),
            "gearbox_oil_temp_c": round(oil_temp, 1),
            "generator_winding_temp_c": round(gen_temp, 1),
            "yaw_error_deg": round(yaw_error, 1),
            "oil_debris_status": oil_debris,
        })

    elif asset_type in ("solar_inverter", "solar_panel_array"):
        # Base healthy values
        irradiance = 850.0 + math.sin(t / 10) * 50.0
        dc_power = 315.0 + math.sin(t / 8) * 25.0
        ac_power = 304.0 + math.sin(t / 8) * 24.0
        efficiency = 96.5 + math.sin(t / 50) * 0.2
        panel_temp = 42.0 + math.sin(t / 15) * 3.5
        dc_arc = "None"
        ground_fault = 14.2 + math.cos(t / 20) * 1.5
        current_imbalance = 1.1 + math.sin(t / 30) * 0.3

        if active_case:
            metrics["status"] = "Warning"
            if "dc_arc_fault" in symptom_tags or "arc_fault" in case_title or "ground_fault_current" in symptom_tags:
                dc_arc = "Arc Detected"
                ground_fault = 345.0 + math.sin(t / 5) * 15.0
                current_imbalance = 17.8 + math.sin(t / 8) * 1.2
                metrics["status"] = "Critical"
            elif "ir_hotspot_detected" in symptom_tags or "hotspot" in case_title:
                panel_temp = 84.2 + math.sin(t / 5) * 2.0
                ac_power = 220.0 + math.sin(t / 8) * 10.0  # low power
                efficiency = 88.2 + math.cos(t / 10) * 0.5
                metrics["status"] = "Warning"

        metrics.update({
            "solar_irradiance_wm2": round(max(0.0, irradiance), 1),
            "dc_power_kw": round(max(0.0, dc_power), 1),
            "ac_power_kw": round(max(0.0, ac_power), 1),
            "inverter_efficiency_pct": round(min(100.0, max(0.0, efficiency)), 2),
            "panel_temp_c": round(panel_temp, 1),
            "dc_arc_fault_status": dc_arc,
            "ground_fault_ma": round(max(0.0, ground_fault), 1),
            "string_current_imbalance_pct": round(max(0.0, current_imbalance), 1),
        })

    elif asset_type in ("battery_rack", "battery_container"):
        # Base healthy values
        charge_discharge = 380.0 + math.sin(t / 15) * 60.0  # positive means discharging
        soc = 68.0 - (int(t / 10) % 60) * 0.2
        soh = 94.2
        cell_temp = 27.5 + math.sin(t / 20) * 1.0
        voltage_delta = 11.5 + math.cos(t / 25) * 1.5
        gas_ppm = 1.8 + math.sin(t / 30) * 0.3

        if active_case:
            metrics["status"] = "Warning"
            if "cell_temp_elevated" in symptom_tags or "gas_detection_alert" in symptom_tags or "thermal" in case_title:
                cell_temp = 68.4 + math.sin(t / 5) * 1.2
                gas_ppm = 124.5 + math.sin(t / 5) * 8.0
                charge_discharge = 0.0  # safety cutoff
                metrics["status"] = "Critical"
            elif "cell_voltage_imbalance" in symptom_tags or "imbalance" in case_title:
                voltage_delta = 74.2 + math.sin(t / 10) * 3.5
                charge_discharge = 120.0 + math.sin(t / 10) * 10.0  # limited charging/discharging
                metrics["status"] = "Warning"

        metrics.update({
            "active_power_kw": round(charge_discharge, 1),
            "state_of_charge_pct": round(min(100.0, max(0.0, soc)), 1),
            "state_of_health_pct": round(soh, 1),
            "cell_temperature_c": round(cell_temp, 1),
            "cell_voltage_delta_mv": round(max(0.0, voltage_delta), 1),
            "gas_detection_h2_ppm": round(max(0.0, gas_ppm), 1),
        })

    return metrics


def check_telemetry_alarms(asset: Asset, metrics: dict) -> list[dict]:
    """Analyze telemetry metrics and flag active alarms.

    Matches anomalies to specific system failure profiles.
    """
    alarms = []
    
    if metrics["asset_type"] == "wind_turbine":
        if metrics["vibration_bearing_mms"] > 8.0:
            alarms.append({
                "code": "ALM-WT-VIB-01",
                "component": "Gearbox Bearing",
                "severity": "Critical",
                "message": f"Drive train vibration ({metrics['vibration_bearing_mms']} mm/s) exceeded safety limit of 8.0 mm/s.",
                "remotely_resolvable": False,  # Physical bearing replacement required
                "rule_code": "WR-GBOX-001"
            })
        if metrics["generator_winding_temp_c"] > 160.0:
            alarms.append({
                "code": "ALM-WT-GEN-02",
                "component": "Generator Stator",
                "severity": "Critical",
                "message": f"Stator winding temperature ({metrics['generator_winding_temp_c']}°C) exceeds safety threshold of 160.0°C.",
                "remotely_resolvable": True,   # Can clear/calibrate after cooling, check fan
                "rule_code": "WR-GEN-001"
            })
        if metrics["yaw_error_deg"] > 3.0:
            alarms.append({
                "code": "ALM-WT-YAW-03",
                "component": "Yaw Drive System",
                "severity": "Warning",
                "message": f"Yaw misalignment ({metrics['yaw_error_deg']}°) exceeded limit of 3.0°.",
                "remotely_resolvable": True,   # Calibrate encoder OTA
                "rule_code": "WR-YAW-001"
            })

    elif metrics["asset_type"] in ("solar_inverter", "solar_panel_array"):
        if metrics["dc_arc_fault_status"] == "Arc Detected":
            alarms.append({
                "code": "ALM-SOL-ARC-01",
                "component": "DC String Combiner",
                "severity": "Critical",
                "message": "DC Arc Fault Alert triggered on String C4. High fire risk.",
                "remotely_resolvable": False,  # Connectors need physical check for rodent/thermal damage
                "rule_code": "WR-INV-001"
            })
        elif metrics["ground_fault_ma"] > 300.0:
            alarms.append({
                "code": "ALM-SOL-GRD-02",
                "component": "DC Grounding Isolation",
                "severity": "Critical",
                "message": f"Ground fault isolation leakage ({metrics['ground_fault_ma']} mA) exceeded limit of 300 mA.",
                "remotely_resolvable": False,
                "rule_code": "WR-INV-001"
            })
        if metrics["panel_temp_c"] > 80.0:
            alarms.append({
                "code": "ALM-SOL-HOT-03",
                "component": "PV Modules",
                "severity": "Warning",
                "message": f"Panel hotspot temperature ({metrics['panel_temp_c']}°C) exceeded normal limit.",
                "remotely_resolvable": False,  # Physical inspection needed
                "rule_code": "WR-SOL-001"
            })

    elif metrics["asset_type"] in ("battery_rack", "battery_container"):
        if metrics["cell_temperature_c"] > 60.0 or metrics["gas_detection_h2_ppm"] > 50.0:
            alarms.append({
                "code": "ALM-BESS-THERM-01",
                "component": "Battery Cells",
                "severity": "Critical",
                "message": f"CRITICAL: Elevated temperature ({metrics['cell_temperature_c']}°C) and H2 gas detection ({metrics['gas_detection_h2_ppm']} ppm) indicating potential thermal runaway.",
                "remotely_resolvable": False,  # Fire suppression/crew dispatch required immediately
                "rule_code": "WR-THERM-001"
            })
        elif metrics["cell_voltage_delta_mv"] > 50.0:
            alarms.append({
                "code": "ALM-BESS-VOLT-02",
                "component": "BMS Controller",
                "severity": "Warning",
                "message": f"Cell voltage delta ({metrics['cell_voltage_delta_mv']} mV) exceeded balanced limit of 50 mV.",
                "remotely_resolvable": True,   # Trigger OTA passive balancing cycle
                "rule_code": "WR-BMS-001"
            })

    return alarms
