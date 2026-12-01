"""Satellite backup backhaul for 5G cell sites.

A cell site may carry a backup backhaul link (`backup_backhaul_type`, e.g. `satellite_leo`).
When its fibre backhaul is cut, the site fails over instead of going dark:
- the emulator raises BACKHAUL_FAILOVER_TO_SATELLITE (MAJOR), not an S1/NG link failure,
  and reports the site as DEGRADED_SATELLITE_BACKUP;
- the incident is still a fibre cut, the site is listed as on backup, and its cells are
  left out of the out-of-service 5G cell count.
Site and cable IDs are read from the synced inventory, never hardcoded.
"""
from __future__ import annotations

import httpx

from backend.app.routing.graph_engine import load_normalized_inventory

COPILOT_URL = "http://127.0.0.1:8002"
EMULATOR_URL = "http://127.0.0.1:8001"


def _satellite_backed_site(inv):
    for site in inv["ran_sites"].values():
        if (site.get("backup_backhaul_type") or "").startswith("satellite") and site.get("backhaul_cable_id"):
            return site
    raise AssertionError("inventory has no satellite-backed RAN site with a fibre backhaul")


def test_backhaul_cut_fails_over_to_satellite_instead_of_outage():
    with httpx.Client(timeout=90.0) as client:
        client.post(f"{COPILOT_URL}/api/v1/region/switch", json={"region_id": "uae_dubai"})
        client.post(f"{COPILOT_URL}/api/v1/faults/reset")

        site = _satellite_backed_site(load_normalized_inventory())
        r = client.post(
            f"{COPILOT_URL}/api/v1/faults/trigger",
            json={"fault_type": "fibre_cut", "target_id": site["backhaul_cable_id"]},
        )
        assert r.status_code == 200, r.text
        inc = r.json()["incident"]

        assert inc["root_cause_type"] == "PHYSICAL_FIBRE_CUT"
        ran = {s["site_id"]: s for s in inc["impact"]["impacted_ran_sites"]}
        assert ran[site["id"]]["problem"] == "BACKHAUL_FAILOVER_TO_SATELLITE"
        assert ran[site["id"]]["on_backup"] == site["backup_backhaul_type"]
        down_cells = sum(len(s["cells"]) for s in ran.values() if not s["on_backup"])
        assert inc["impact"]["impacted_5g_cell_count"] == down_cells
        assert not any(a["specific_problem"] == "GNODEB_S1_NG_LINK_FAILURE" and a["resource_id"] == site["id"]
                       for a in inc["alarms"])

        pm = {p["site_id"]: p for p in client.get(f"{EMULATOR_URL}/ericsson-enm/api/v1/ran-sites").json()["pm_telemetry"]}
        assert pm[site["id"]]["operational_state"] == "DEGRADED_SATELLITE_BACKUP"

        client.post(f"{COPILOT_URL}/api/v1/faults/reset")
        pm = {p["site_id"]: p for p in client.get(f"{EMULATOR_URL}/ericsson-enm/api/v1/ran-sites").json()["pm_telemetry"]}
        assert pm[site["id"]]["operational_state"] == "ENABLED_NORMAL"


def test_backhaul_cut_without_backup_still_takes_site_down():
    with httpx.Client(timeout=90.0) as client:
        client.post(f"{COPILOT_URL}/api/v1/faults/reset")
        r = client.post(f"{COPILOT_URL}/api/v1/faults/trigger", json={"scenario_id": "szr_canal_fibre_cut"})
        assert r.status_code == 200, r.text
        ran = r.json()["incident"]["impact"]["impacted_ran_sites"]
        assert ran and all(s["on_backup"] is None for s in ran)
        assert r.json()["incident"]["impact"]["impacted_5g_cell_count"] == sum(len(s["cells"]) for s in ran)

        pm = {p["site_id"]: p for p in client.get(f"{EMULATOR_URL}/ericsson-enm/api/v1/ran-sites").json()["pm_telemetry"]}
        assert all(pm[s["site_id"]]["operational_state"] == "DISABLED_BACKHAUL_DOWN" for s in ran)
        client.post(f"{COPILOT_URL}/api/v1/faults/reset")
