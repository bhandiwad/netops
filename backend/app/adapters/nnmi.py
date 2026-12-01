"""OpenText NNMi (Network Node Manager i) incident -> canonical alarm bridge.

NNMi reports IP-layer incidents (InterfaceDown, NodeDown, ConnectionDown, ...)
keyed by its own device and interface names. The correlation engine only links
alarms whose resources exist in the normalized inventory, so this module
resolves each incident against that inventory:

* ``sourceNodeName`` (e.g. ``rtr-qz.metro.example``) -> inventory node id, by
  matching hostname tokens against ``network_nodes`` ids/names.
* The peer router is found in ``peerNodeName`` (if the forwarder adds it) or in
  the interface / connection text (``sourceObjectName``, ``formattedMessage``),
  and accepted only if an ``ip_links`` row joins the two routers.
* A resolved IP link carries its underlay (wavelength or cable) in ``extra`` so
  the alarm clusters with optical/fibre alarms on the same transport.
* A NodeDown is keyed on the node id and flagged ``extra.device_down`` so the
  clusterer can join it to alarms on that router's own IP links.

No topology IDs are hardcoded: everything is read from the inventory passed in.
Field names follow NNMi's incident model (name, severity, lifecycleState,
sourceNodeName, sourceObjectName, formattedMessage, originOccurrenceTime, uuid,
id, category, family); validate them against the deployed NNMi version.
"""
from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any

# NNMi severities that describe an active fault. NORMAL is informational / cleared.
_ACTIVE_SEVERITIES = {"CRITICAL", "MAJOR", "MINOR", "WARNING"}
_CLOSED_LIFECYCLE = {"CLOSED", "COMPLETED"}
# NNMi incidents meaning the whole device is unreachable (its links go down with it).
_DEVICE_DOWN_NAMES = {"NODEDOWN", "NODEORCONNECTIONDOWN"}
_TOKEN_SPLIT = re.compile(r"[^A-Za-z0-9_]+")


def _tokens(text: str | None) -> list[str]:
    return [t for t in _TOKEN_SPLIT.split(text or "") if t]


def _snake(name: str) -> str:
    """`InterfaceDown` -> `INTERFACE_DOWN`; `SNMP Link Down` -> `SNMP_LINK_DOWN`."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name.strip())
    return re.sub(r"[^A-Za-z0-9]+", "_", spaced).strip("_").upper()


def _iso_time(value: Any) -> str:
    """Accept ISO-8601 strings or epoch milliseconds/seconds; default to now (UTC)."""
    if isinstance(value, (int, float)):
        secs = value / 1000.0 if value > 1e11 else float(value)
        return datetime.fromtimestamp(secs, tz=timezone.utc).isoformat()
    if isinstance(value, str) and value.strip():
        return value.strip()
    return datetime.now(timezone.utc).isoformat()


class _InventoryIndex:
    """Lookup tables built once per batch from `load_normalized_inventory()`."""

    def __init__(self, inv: dict[str, Any]) -> None:
        self.node_by_key: dict[str, str] = {}
        for nid, node in (inv.get("nodes") or {}).items():
            self.node_by_key.setdefault(str(nid).upper(), nid)
            name = node.get("name")
            if name:
                self.node_by_key.setdefault(str(name).upper(), nid)
        self.link_by_pair: dict[frozenset[str], dict[str, Any]] = {}
        for link in inv.get("ip_links") or []:
            self.link_by_pair[frozenset((link["node_a"], link["node_b"]))] = link
        self.wavelength_ids = set((inv.get("wavelengths") or {}).keys())
        self.cable_ids = set((inv.get("cables") or {}).keys())

    def resolve_node(self, hostname: str | None) -> str | None:
        if not hostname:
            return None
        whole = hostname.strip().upper()
        if whole in self.node_by_key:
            return self.node_by_key[whole]
        for tok in _tokens(hostname):
            hit = self.node_by_key.get(tok.upper())
            if hit:
                return hit
        return None

    def resolve_peer(self, node_id: str, *texts: str | None) -> str | None:
        """First node named in the texts that shares an IP link with `node_id`."""
        for text in texts:
            for tok in _tokens(text):
                peer = self.node_by_key.get(tok.upper())
                if peer and peer != node_id and frozenset((node_id, peer)) in self.link_by_pair:
                    return peer
        return None

    def underlay_extra(self, underlay_id: str) -> dict[str, str]:
        if underlay_id in self.wavelength_ids:
            return {"och_id": underlay_id}
        if underlay_id in self.cable_ids:
            return {"cable_id": underlay_id}
        return {}


def nnmi_incidents_to_alarms(
    incidents: list[dict[str, Any]],
    inv: dict[str, Any],
) -> dict[str, Any]:
    """Map NNMi incidents to canonical alarm dicts and report how each was resolved.

    Returns ``{"alarms": [...], "report": {"link": n, "node_only": n,
    "unmapped": [names], "ignored": n}}``. Unmapped incidents are still emitted
    (with NNMi's own names) so nothing reported by NNMi is silently dropped.
    """
    idx = _InventoryIndex(inv)
    alarms: list[dict[str, Any]] = []
    report: dict[str, Any] = {"link": 0, "node_only": 0, "unmapped": [], "ignored": 0}

    for pos, inc in enumerate(incidents):
        severity = str(inc.get("severity") or "").upper()
        lifecycle = str(inc.get("lifecycleState") or "").upper().rsplit(".", 1)[-1]
        if severity not in _ACTIVE_SEVERITIES or lifecycle in _CLOSED_LIFECYCLE:
            report["ignored"] += 1
            continue

        name = str(inc["name"])
        host = str(inc["sourceNodeName"])
        obj = inc.get("sourceObjectName") or ""
        message = inc.get("formattedMessage") or f"{name} on {host} {obj}".strip()
        ref = inc.get("uuid") or inc.get("id") or f"{pos}"

        node_id = idx.resolve_node(host)
        extra: dict[str, Any] = {"nnmi_source_node": host, "nnmi_source_object": obj, "nnmi_incident_ref": str(ref)}
        if node_id is None:
            resource_id = f"{host}:{obj}" if obj else host
            node_id_out = host
            report["unmapped"].append(host)
        else:
            node_id_out = node_id
            peer = idx.resolve_peer(node_id, inc.get("peerNodeName"), obj, message)
            if peer:
                link = idx.link_by_pair[frozenset((node_id, peer))]
                resource_id = link["id"]
                extra.update({"peer_node": peer, "transport_id": link["underlay_id"]})
                extra.update(idx.underlay_extra(link["underlay_id"]))
                report["link"] += 1
            else:
                # A node-level incident (NodeDown) names the device itself as its source object.
                about_node = not obj or idx.resolve_node(obj) == node_id
                resource_id = node_id if about_node else f"{node_id}:{obj}"
                if about_node and name.replace(" ", "").upper() in _DEVICE_DOWN_NAMES:
                    extra["device_down"] = True
                report["node_only"] += 1

        alarms.append({
            "alarm_id": f"NNMI-{ref}",
            "scenario_id": None,
            "source_oem": "nnmi",
            "protocol": "NNMi-Incident",
            "layer": "ip_mpls",
            "resource_id": resource_id,
            "node_id": node_id_out,
            "severity": severity,
            "specific_problem": f"NNMI_{_snake(name)}",
            "probable_cause": str(inc.get("category") or inc.get("family") or name),
            "raw_text": f"[NNMi] {message}",
            "raised_at": _iso_time(inc.get("originOccurrenceTime") or inc.get("firstOccurrenceTime")),
            "extra": extra,
        })

    return {"alarms": alarms, "report": report}
