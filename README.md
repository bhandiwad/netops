# Pandita AI — Autonomous Telco NOC, Fibre-Cut Assurance & SRLG Resilience Copilot

> **From 10,000 Raw Multi-Vendor Alarms → Connected Causal Graph Clusters → Exact Slack-Compensated Dig Coordinates & Gated Remediation in Seconds.**

An end-to-end, topology-agnostic, protocol-authentic **Network Operations Center (NOC) & Outside-Plant (OSP) Fibre Assurance Platform** built for **converged mobile/fixed national operators**, **pure-play metro fibre & data-centre interconnect (DCI) specialists**, **high-density 4G/5G RAN & microwave operators**, and **global subsea & wholesale carriers**.

Unlike demo prototypes that hardcode topology rules or let chatbots guess network state, this platform enforces:
1. **100% Topology-Agnostic Modular Engine (`backend/app/`)** — Normalized 6-layer PostgreSQL + PostGIS inventory (`osp_ducts`, `osp_cables`, `oms_links`, `optical_channels`, `ip_links`, `ran_sites`, `gpon_clusters`, `subsea_cables`, `customer_services`), connected-subgraph multi-fault alarm clustering, dynamic NetworkX Dijkstra optical rerouting, and pluggable `@register_classifier` strategy plugins. Enforced on every commit by [`scripts/check_no_hardcoded_topology.py`](scripts/check_no_hardcoded_topology.py).
2. **Deterministic Physics & Spatial Geometry** — Byte-level Telcordia SR-4731 Rev 2 (`.sor`) binary OTDR parsing & CRC-16 verification (`shared/sor_codec.py`), PostGIS street-trench interpolation subtracting upstream manhole slack coils & helical stranding, and continuous Shared-Risk Link Group (SRLG) route-diversity auditing.
3. **Citation-Locked AI Copilot & `pgvector` Semantic RAG** — Retrieves operator Method of Procedure (MOP) runbooks from `backend/app/knowledge/runbooks.json` via `pgvector` `vector(64)` cosine similarity, synthesizes an evidence-locked engineering brief (`Anthropic Claude` / `OpenAI GPT` or deterministic fallback), and stages **human-gated northbound actions** across **Jira Service Management**, **ServiceNow ITSM/FSM**, and **Ciena MCP**.

---

## New Team Member? Start Here (Zero Telecom Background Required!)

We wrote a complete **Software Engineer Onboarding Suite** so any backend or frontend developer can contribute effectively on Day 1 without prior telecom experience:

| Guide | Read Time | What You Will Learn |
| :--- | :-: | :--- |
| **[`docs/01_TELCO_PRIMER_FOR_ENGINEERS.md`](docs/01_TELCO_PRIMER_FOR_ENGINEERS.md)** | 15 min | Visual crash course translating OSP slack loops, `.sor` Fresnel spikes, DWDM `OCh`/`OMS`/`Pre-FEC BER`/`SOP`, GPON `Dying Gasp`, 5G `LVD`, E-Band `ACM`, and `SRLG` into CS primitives + full Acronym Glossary. |
| **[`docs/02_SYSTEM_ARCHITECTURE_AND_DATA_FLOW.md`](docs/02_SYSTEM_ARCHITECTURE_AND_DATA_FLOW.md)** | 10 min | Normalized PostgreSQL/PostGIS table reference, multi-fault graph clustering algorithm, and `@register_classifier` plugin lifecycle. |
| **[`docs/03_DEVELOPER_CONTRIBUTION_GUIDE.md`](docs/03_DEVELOPER_CONTRIBUTION_GUIDE.md)** | 10 min | Copy-paste recipes for adding a new `HypothesisClassifier`, loading a new city dataset (`TELCO_DATASET_PATH`), adding typed React views, and passing CI gates. |
| **[`docs/04_API_AND_CONNECTOR_CONTRACTS.md`](docs/04_API_AND_CONNECTOR_CONTRACTS.md)** | Ref | Complete REST API endpoints, TMF642 JSON schema, 12-OEM connector protocols, and mathematical formulas. |
| **[`CONTRIBUTING.md`](CONTRIBUTING.md)** | 3 min | Branching workflow, anti-hardcoding rules, Light/Dark UI parity, and PR checklist. |

---

## System Architecture

```mermaid
flowchart TB
    subgraph Southbound["12 Telco OEM Systems / Reference Emulator (:8001)"]
        direction LR
        GIS["Lepton SmartInventory GIS\n(OGC WFS 2.0 GeoJSON)"]
        OTDR["VIAVI ONMSi & EXFO Nova\n(Binary SR-4731 .sor OTDR)"]
        DWDM["Ciena MCP 7.2 & Nokia NSP 24.8\n(RESTCONF / OpenConfig gNMI)"]
        OSS["NMSWorks CygNet OSS & NetBox\n(TMF639 / TMF642 / Circuits)"]
        RAN["Ericsson ENM 5G RAN & GenieACS\n(3GPP TS 32.435 XML + G.984 PLOAM)"]
        SUBSEA["Subsea CLS PFE & C-OTDR\n(HV Constant-Current + Repeater Spans)"]
        BSS["Comviva BlueMarble BSS\n(TMF629 Customer + TMF638 SLA)"]
        WIRE["Cisco / Juniper / Huawei Stream\n(UDP Syslog :15514 + SNMPv2c :15162)"]
    end

    subgraph Streaming["Relational, Spatial & Event Data Plane (Docker)"]
        KAFKA["Redpanda / Kafka Broker (:19092)\nTopic: noc.alarms.raw"]
        PG["PostgreSQL 16 + PostGIS 3.4 + pgvector (:5433)\nNormalized 6-Layer Inventory • Duct/Cable Geometry • vector(64) Runbooks"]
    end

    subgraph Engine["Modular NOC Copilot Engine (:8002 — backend/app/)"]
        SOR["shared/sor_codec.py\nBinary SR-4731 (.sor) & CRC-16"]
        LOC["spatial/postgis_locator.py\nSlack-Loop & Helix Pinpointer"]
        CLUST["correlation/clusterer.py\nConnected-Subgraph Multi-Fault Partitioner"]
        CLF["correlation/classifiers/*\nPluggable @register_classifier Plugins"]
        GRAPH["routing/graph_engine.py\nSRLG Auditor & Dynamic Dijkstra Rerouter"]
        RAG["adapters/embeddings.py + pipeline.py\npgvector Cosine RAG + Citation-Locked AI"]
    end

    subgraph Northbound["Human-Gated Northbound Execution"]
        JIRA["Jira Service Management\n(/rest/api/3/issue)"]
        SNOW["ServiceNow ITSM & FSM\n(incident + wm_order)"]
        MCP_ACT["Ciena MCP Hitless Reroute\n(/nsa/api/v1/fres/{och}/reroute)"]
    end

    Southbound --> KAFKA & PG
    WIRE --> Engine
    KAFKA --> CLUST
    OTDR --> SOR --> LOC --> PG
    PG --> CLUST --> CLF
    CLF --> GRAPH & RAG
    RAG -->|Engineer Approval Gate| JIRA & SNOW & MCP_ACT
```

---

## Multi-Region & Multi-Operator Reference Topologies

Switchable in real time from the top navigation bar across **UAE — Dubai Metro (`AED`)** ([`emulators/datasets/dubai_metro.json`](emulators/datasets/dubai_metro.json)) and **India — Delhi NCR (`INR`)** ([`emulators/datasets/delhi_ncr_metro.json`](emulators/datasets/delhi_ncr_metro.json)) — or swappable via `TELCO_DATASET_PATH`:

| Region | Customer Profile | Active Network Layers & Focus |
| :--- | :--- | :--- |
| **India — Delhi NCR** (`INR`) | **Metro Fibre, Dark Fibre & DCI** | Gurugram Cyber City – Aerocity – Connaught Place – Nehru Place – Noida / Greater Noida AI DC ring, 100G/400G DWDM waves, Yamuna bridge SRLG audits, and live 1625nm OTDR monitoring. |
| **India — Delhi NCR** (`INR`) | **4G/5G RAN + Metro Fibre + Microwave** | High-density 4G/5G RAN hub-and-tail gNodeBs, 80 GHz E-Band monsoon rain-fade vs. hardware disambiguation, rectifier AC grid / VRLA battery LVD countdowns, and GPON `Dying Gasp` filtering. |
| **UAE — Dubai Metro** (`AED`) | **Converged 4G/5G + Fibre + Enterprise** | Full 6-layer stack: OSP fibre, Ciena/Nokia DWDM, Cisco/Juniper IP/MPLS, Ericsson/Nokia 5G RAN hub-and-tail sites, GPON FTTH, and Enterprise SLAs. |
| **UAE — Dubai Metro** (`AED`) | **Subsea CLS + 400G DCI + Wholesale** | Subsea Cable Landing Station (`CLS`), Power Feed Equipment (`PFE`) high-voltage shunt fault isolation, Coherent OTDR (`C-OTDR`) repeater span localization, and Pre-FEC BER tracking. |

### Eight Verified End-to-End Fault Scenarios

| # | Scenario | Classifier Plugin | Root Cause Isolated & Gated Actions |
| :-: | :--- | :--- | :--- |
| **1** | **Metro Trunk Fibre Cut + Hidden SRLG Backup Failure** | `physical_fiber_duct_cut` | Reflective `.sor` break on 144F trunk (`7,780m` optical → `7,591m` trench, avoiding `189m` dig error); dynamically computes disjoint inland Dijkstra reroute + ServiceNow FSM crew dispatch. |
| **2** | **Dual-Homed Bank HQ Outage via Shared Manhole Chamber** | `physical_fiber_duct_cut` | Civil trench damage severs dual cables inside shared duct `D-DG-EGB` / chamber `J_DG`, exposing hidden SRLG breach on dual-homed bank L3VPN. |
| **3** | **Hub Site Backhaul Fibre Cut with LEO Satellite Failover** | `physical_fiber_duct_cut` | Fibre cut on a trunk that is also a 5G hub site's backhaul; the site's satellite backup terminal takes over, so it is reported **on satellite backup (degraded), not down**, and its cells are left out of the outage count. A Platinum 100G wave sharing the trunk (hidden SRLG) still goes fully down and drives the splice dispatch. |
| **4** | **Premises Power Blackout ('Dying Gasp') vs. Fibre Cut** | `power_dying_gasp` | G.984 `dying-gasp` burst + live 1625nm `.sor` continuity check confirms utility AC blackout → **suppresses false OSP splicing truck roll**. |
| **5** | **Pre-Failure DWDM Optical OSNR & Pre-FEC BER Degradation** | `optical_degradation_tca` | Pre-FEC BER (`8.4e-4`) & OSNR (`14.2 dB`) TCA matched to `+4.8 dB` non-reflective pinched splice → proactively shifts 100G wave before FEC cliff. |
| **6** | **5G Hub Site Rectifier AC Loss & Battery LVD Countdown** | `ran_site_power_lvd` | Commercial AC loss at 5G hub site (`44.1V` approaching `43.2V` LVD, `36m` left before 3-site cascade) → dispatches emergency mobile diesel generator. |
| **7** | **80 GHz E-Band Microwave Rain-Fade vs. Hardware Fault** | `microwave_weather_fade` | `42 mm/hr` rain squall attenuates 80 GHz link (`-69.4 dBm`) with automatic `ACM -> QPSK` downshift → **suppresses false tower-climber ODU replacement**. |
| **8** | **Subsea Wet-Plant Repeater Shunt & C-OTDR Localization** | `subsea_wetplant_shunt` | CLS `PFE` voltage drop (`+2,890V`, `318.5mA` earth leakage) + `C-OTDR` shunt at `412.6 km` → stages single-end PFE feed & terrestrial DCI wave reroute. |

---

## Modular Repository Structure

```text
├── .github/
│   ├── workflows/ci.yml            # GitHub Actions CI (PostGIS + anti-hardcoding + pytest + tsc/vite)
│   └── PULL_REQUEST_TEMPLATE.md    # Team PR checklist
├── docker-compose.yml              # PostgreSQL 16 (PostGIS + pgvector) on :5433 & Redpanda on :19092
├── pyproject.toml                  # Python package & pytest configuration
├── requirements.txt                # Python 3.11+ dependencies
├── start.sh                        # Single-command launcher for Docker + Emulator + Backend + UI
├── scripts/
│   └── check_no_hardcoded_topology.py # CI gate verifying zero topology IDs inside backend/app/
├── shared/
│   └── sor_codec.py                # Binary Telcordia SR-4731 Rev 2 (.sor) generator, parser & CRC-16
├── emulators/
│   ├── datasets/
│   │   ├── dubai_metro.json        # UAE — Dubai Metro reference topology (AED)
│   │   └── delhi_ncr_metro.json    # India — Delhi NCR reference topology (INR, 2 profiles)
│   └── emu/
│       ├── spec.py                 # Declarative JSON dataset loader
│       ├── roads.py                # OSRM street-following geometry + SHA-256 topology cache
│       └── server.py               # FastAPI 12-OEM Protocol Emulator (:8001) + Syslog/SNMP/Kafka
├── backend/
│   └── app/
│       ├── db.py                   # Normalized 6-layer PostGIS + pgvector schema & connector store
│       ├── main.py                 # NOC Copilot FastAPI routes (:8002) + UDP/Kafka consumers
│       ├── engine.py               # Clean public facade re-exporting modular subsystems
│       ├── schemas/                # Typed Pydantic API, alarm, cluster & hypothesis contracts
│       ├── adapters/               # Southbound/Northbound OEM interfaces, registry & 64-d embeddings
│       ├── spatial/                # PostGIS slack-coil & helical stranding street localizer
│       ├── routing/                # Dynamic NetworkX Dijkstra rerouter, SRLG auditor & 6-layer DAG
│       ├── correlation/            # Connected-subgraph clusterer, pipeline & 6 @register_classifier plugins
│       └── knowledge/
│           └── runbooks.json       # Declarative MOP runbook corpus indexed into pgvector
├── frontend/                       # React 18 + TypeScript + Tailwind CSS + MapLibre GL (:5173)
│   └── src/
│       ├── App.tsx                 # Top-level theme/navigation shell
│       ├── types/api.ts            # Strict TypeScript interfaces mirroring backend contracts
│       ├── api/client.ts           # Typed API client
│       ├── views/                  # WorkspaceView, TopologyView, TelemetryView, ConnectorsView
│       └── components/             # OspMap, OtdrTracePanel, MultiLayerGraph, ConfigModals
├── tests/
│   ├── test_noc_copilot.py         # Binary .sor, all 8 scenarios, 3GPP XML & 10k storm tests
│   └── test_architecture_and_graph.py # Anti-hardcoding, Dijkstra reroute & concurrent multi-fault tests
└── docs/                           # 01..04 Developer Onboarding & Architecture Guides
```

---

## Quick Start & Verification

```bash
# 1. Install dependencies (first time only)
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
(cd frontend && npm install)

# 2. Launch PostGIS + Redpanda + Emulator (:8001) + Backend (:8002) + UI (:5173)
./start.sh
```
Open **`http://127.0.0.1:5173`** in your browser.

### Run All Engineering Gates
```bash
# Gate 1: Verify zero hardcoded topology IDs in backend/app/
.venv/bin/python scripts/check_no_hardcoded_topology.py

# Gate 2: Run full integration & multi-fault graph test suite
.venv/bin/pytest -v

# Gate 3: Run strict TypeScript check + Vite production build
(cd frontend && npm run build)
```
