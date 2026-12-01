"""OpenText NNMi -> copilot alarm bridge (`POST /api/v1/ingest/nnmi`).

Validates:
1. Pure mapping on a synthetic inventory: hostname -> node, interface text -> peer,
   IP link + underlay resolution, unmapped and ignored incidents.
2. On the live reference inventory: NNMi alarms for both ends of an IP link land in
   the same causal cluster as an optical alarm on that link's underlay.
3. The live endpoint collapses a link-down pair into one incident and reports the mapping.
4. A NodeDown joins the alarms on that router's own links; nothing else.
5. Incident ids are stable and distinct; later alarms attach to the open incident and never
   reset one that engineers already approved.
Topology IDs are read from the inventory, never hardcoded.
"""
from __future__ import annotations

from datetime import datetime, timezone
import uuid

import httpx

from backend.app.adapters.nnmi import nnmi_incidents_to_alarms
from backend.app.correlation.clusterer import cluster_alarms_by_dependency_graph, stable_cluster_id
from backend.app.routing.graph_engine import load_normalized_inventory

COPILOT_URL = "http://127.0.0.1:8002"

SYNTH_INV = {
    "nodes": {"AAA": {"name": "Alpha POP"}, "BBB": {"name": "Bravo POP"}, "CCC": {"name": "Charlie POP"}},
    "ip_links": [{"id": "IPL-AAA-BBB", "node_a": "AAA", "node_b": "BBB", "underlay_id": "WAVE-1"}],
    "wavelengths": {"WAVE-1": {}},
    "cables": {"FIBRE-9": {}},
}


def _incident(host: str, obj: str, **kw):
    return {"name": "InterfaceDown", "severity": "CRITICAL", "sourceNodeName": host, "sourceObjectName": obj, **kw}


def test_mapper_resolves_link_node_unmapped_and_ignored():
    out = nnmi_incidents_to_alarms(
        [
            _incident("rtr-aaa.metro.example", "HundredGigE0/1/0/BBB", uuid="u1", originOccurrenceTime=1700000000000),
            _incident("BBB", "et-0/0/9", peerNodeName="rtr-aaa"),        # peer from forwarder field
            _incident("ccc-core", "ge-0/0/1"),                           # node known, no IP link to a peer
            _incident("unknown-switch-7", "Gi1/0/1"),                    # not in inventory
            _incident("rtr-aaa", "x", severity="NORMAL"),                 # informational -> ignored
            _incident("rtr-aaa", "x", lifecycleState="com.hp.nms.incident.lifecycle.Closed"),  # closed -> ignored
        ],
        SYNTH_INV,
    )
    alarms, rep = out["alarms"], out["report"]
    assert rep == {"link": 2, "node_only": 1, "unmapped": ["unknown-switch-7"], "ignored": 2}
    assert len(alarms) == 4

    a0, a1, a2, a3 = alarms
    assert a0["resource_id"] == a1["resource_id"] == "IPL-AAA-BBB"
    assert a0["node_id"] == "AAA" and a1["node_id"] == "BBB"
    assert a0["extra"]["och_id"] == "WAVE-1" and a0["extra"]["peer_node"] == "BBB"
    assert a0["alarm_id"] == "NNMI-u1" and a0["specific_problem"] == "NNMI_INTERFACE_DOWN"
    assert a0["raised_at"].startswith("2023-11-14") and a0["layer"] == "ip_mpls"
    assert a2["resource_id"] == "CCC:ge-0/0/1" and "och_id" not in a2["extra"]
    assert a3["node_id"] == "unknown-switch-7" and a3["resource_id"] == "unknown-switch-7:Gi1/0/1"


def _pick_ip_link(inv):
    for link in inv["ip_links"]:
        if link["underlay_id"] in inv["wavelengths"] or link["underlay_id"] in inv["cables"]:
            return link
    raise AssertionError("reference inventory has no IP link with a known underlay")


def test_nnmi_alarms_cluster_with_optical_alarm_on_same_underlay():
    inv = load_normalized_inventory()
    link = _pick_ip_link(inv)
    a, b, underlay = link["node_a"], link["node_b"], link["underlay_id"]
    mapped = nnmi_incidents_to_alarms(
        [_incident(f"rtr-{a.lower()}.example", f"et-0/0/{b}"), _incident(f"rtr-{b.lower()}.example", f"Hu0/1/0/{a}")],
        inv,
    )
    assert mapped["report"]["link"] == 2
    key = "och_id" if underlay in inv["wavelengths"] else "cable_id"
    optical = {
        "alarm_id": f"OPT-{uuid.uuid4().hex[:6]}", "source_oem": "ciena_mcp", "protocol": "TMF642",
        "layer": "dwdm_optical", "resource_id": underlay, "node_id": a, "severity": "CRITICAL",
        "specific_problem": "OTU4_LOF", "probable_cause": "Loss of frame", "raw_text": "test",
        "raised_at": datetime.now(timezone.utc).isoformat(), "extra": {key: underlay},
    }
    clusters = cluster_alarms_by_dependency_graph(mapped["alarms"] + [optical], inv)
    assert len(clusters) == 1
    assert len(clusters[0].alarms) == 3


def test_ingest_nnmi_endpoint_collapses_link_pair_into_one_incident():
    link = _pick_ip_link(load_normalized_inventory())
    a, b = link["node_a"], link["node_b"]
    run = uuid.uuid4().hex[:8]
    with httpx.Client(timeout=30.0) as client:
        client.post(f"{COPILOT_URL}/api/v1/faults/reset")
        r = client.post(
            f"{COPILOT_URL}/api/v1/ingest/nnmi",
            json={"incidents": [
                _incident(f"rtr-{a}", f"et-0/0/{b}", uuid=f"{run}-1"),
                _incident(f"rtr-{b}", f"Hu0/1/0/{a}", uuid=f"{run}-2"),
                _incident("rtr-aaa", "x", severity="NORMAL", uuid=f"{run}-3"),
            ]},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["received"] == 3
        assert body["mapping"]["link"] == 2 and body["mapping"]["ignored"] == 1
        assert len(body["incident_ids"]) == 1

        # Invalid payloads are rejected at the boundary
        assert client.post(f"{COPILOT_URL}/api/v1/ingest/nnmi", json={"incidents": []}).status_code == 422
        assert client.post(f"{COPILOT_URL}/api/v1/ingest/nnmi", json={"incidents": [{"name": "X"}]}).status_code == 422
        client.post(f"{COPILOT_URL}/api/v1/faults/reset")


def _router_with_two_links(inv):
    for nid in inv["nodes"]:
        links = [l for l in inv["ip_links"] if nid in (l["node_a"], l["node_b"])]
        peers = {l["node_b"] if l["node_a"] == nid else l["node_a"] for l in links}
        if len(peers) >= 2:
            return nid, sorted(peers)
    raise AssertionError("reference inventory has no router with two IP-link peers")


def test_node_down_joins_alarms_on_its_own_links_only():
    inv = load_normalized_inventory()
    node, (peer1, peer2) = _router_with_two_links(inv)
    far = next(l for l in inv["ip_links"] if node not in (l["node_a"], l["node_b"]))
    mapped = nnmi_incidents_to_alarms(
        [
            {"name": "NodeDown", "severity": "CRITICAL", "sourceNodeName": f"rtr-{node}.example",
             "sourceObjectName": f"rtr-{node}.example", "uuid": "nd"},
            _incident(f"rtr-{peer1}", f"et-0/0/{node}", uuid="l1"),
            _incident(f"rtr-{far['node_a']}", f"et-0/0/{far['node_b']}", uuid="far"),
        ],
        inv,
    )
    node_down = mapped["alarms"][0]
    assert node_down["resource_id"] == node and node_down["extra"]["device_down"] is True
    clusters = cluster_alarms_by_dependency_graph(mapped["alarms"], inv)
    by_alarm = {a.alarm_id: c.cluster_id for c in clusters for a in c.alarms}
    assert by_alarm["NNMI-nd"] == by_alarm["NNMI-l1"]
    assert by_alarm["NNMI-far"] != by_alarm["NNMI-nd"]


def test_stable_cluster_id_is_url_safe_deterministic_and_distinct():
    a, b = "C_SODC:HundredGigE0/0/0/1", "C_SODC:HundredGigE0/0/0/2"
    assert stable_cluster_id(a) == stable_cluster_id(a)
    assert stable_cluster_id(a) != stable_cluster_id(b)
    assert stable_cluster_id("x:Gi0/1") != stable_cluster_id("x:Gi0-1")
    assert all(ch.isalnum() or ch == "-" for ch in stable_cluster_id(a))


def _incident_row(client, incident_id):
    incidents = client.get(f"{COPILOT_URL}/api/v1/overview").json()["incidents"]
    return next(i for i in incidents if i["incident_id"] == incident_id)


def test_ingest_keeps_incidents_distinct_and_attaches_later_alarms():
    inv = load_normalized_inventory()
    link = _pick_ip_link(inv)
    a, b = link["node_a"], link["node_b"]
    run = uuid.uuid4().hex[:8]
    url = f"{COPILOT_URL}/api/v1/ingest/nnmi"
    with httpx.Client(timeout=60.0) as client:
        client.post(f"{COPILOT_URL}/api/v1/faults/reset")

        # Two unrelated interfaces on one router -> two incidents, not one overwritten id
        ids = client.post(url, json={"incidents": [
            _incident(f"rtr-{a}", "HundredGigE0/0/0/1", uuid=f"{run}-p1"),
            _incident(f"rtr-{a}", "HundredGigE0/0/0/2", uuid=f"{run}-p2"),
        ]}).json()["incident_ids"]
        assert len(set(ids)) == 2

        # Both ends of a link sent in separate requests -> one incident holding both alarms
        first = client.post(url, json={"incidents": [_incident(f"rtr-{a}", f"et-0/0/{b}", uuid=f"{run}-1")]}).json()
        second = client.post(url, json={"incidents": [_incident(f"rtr-{b}", f"Hu0/1/0/{a}", uuid=f"{run}-2")]}).json()
        assert first["incident_ids"] == second["incident_ids"]
        inc_id = first["incident_ids"][0]
        assert _incident_row(client, inc_id)["alarm_count"] == 2

        # After approval, a resend and a new alarm attach without resetting the incident
        approved = client.post(f"{COPILOT_URL}/api/v1/incidents/{inc_id}/approve", json={}).json()["incident"]
        assert approved["status"] == "APPROVED_EXECUTED"
        client.post(url, json={"incidents": [_incident(f"rtr-{b}", f"Hu0/1/0/{a}", uuid=f"{run}-2")]})
        client.post(url, json={"incidents": [_incident(f"rtr-{a}", f"et-0/0/{b}", uuid=f"{run}-3")]})
        row = _incident_row(client, inc_id)
        assert row["status"] == "APPROVED_EXECUTED"
        assert row["alarm_count"] == 3
        assert len(row["executed_actions"]) == len(approved["executed_actions"]) > 0
        client.post(f"{COPILOT_URL}/api/v1/faults/reset")
