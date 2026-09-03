"""
TideForge Domain Models — Enumerations
SIH2026 · SIH26006 · Ministry of Steel

All enums are stable domain types.
Do not add members without a corresponding ADR.
"""

from enum import StrEnum


class FeasibilityStatus(StrEnum):
    """
    Port/berth/vessel feasibility assessment result.

    FEASIBLE    — all constraints satisfied; proceed to economics.
    CONDITIONAL — feasible subject to additional conditions (tide window,
                  dredging schedule, etc.). Must be accompanied by a note.
    REJECTED    — hard constraint violated; must not proceed.
    UNKNOWN     — assessment not yet performed or data unavailable.
    """

    FEASIBLE = "FEASIBLE"
    CONDITIONAL = "CONDITIONAL"
    REJECTED = "REJECTED"
    UNKNOWN = "UNKNOWN"


class DecisionRecommendation(StrEnum):
    """
    Top-level chartering decision output.

    FIX         — charter now for the full required volume.
    WAIT        — do not charter; defer decision.
    PARTIAL_FIX — charter a fraction of required volume now.

    NOTE: This value must come from the optimization engine,
    never from an LLM or rule-of-thumb heuristic.
    """

    FIX = "FIX"
    WAIT = "WAIT"
    PARTIAL_FIX = "PARTIAL_FIX"


class RiskProfile(StrEnum):
    """
    Procurement risk preference stated by the operator.

    COST_FOCUSED    — minimise expected freight cost; accept supply risk.
    BALANCED        — balance cost and supply security.
    SUPPLY_SECURITY — ensure supply continuity; accept higher expected cost.
    """

    COST_FOCUSED = "COST_FOCUSED"
    BALANCED = "BALANCED"
    SUPPLY_SECURITY = "SUPPLY_SECURITY"


class ProvenanceQuality(StrEnum):
    """
    Data provenance quality hierarchy.

    AUTHORITATIVE     — official government or statutory authority source
                        (Ministry of Steel, Port Authority, VCTPL, etc.).
    PUBLIC_THIRD_PARTY — reputable public source (Baltic Exchange, UNCTAD,
                         World Bank, S&P Global Platts in public form).
    LICENSED          — commercially licensed data (Clarksons, Drewry,
                         VesselsValue, etc.).
    ENTERPRISE        — internal operational data from a partner enterprise.
    SYNTHETIC         — generated / simulated data.
                        MUST always be explicitly labelled.
                        MUST NOT drive live chartering decisions.
    UNKNOWN           — provenance not established.
                        MUST NOT drive decisions.

    Order from highest to lowest trust:
    AUTHORITATIVE > PUBLIC_THIRD_PARTY > LICENSED > ENTERPRISE > SYNTHETIC > UNKNOWN
    """

    AUTHORITATIVE = "AUTHORITATIVE"
    PUBLIC_THIRD_PARTY = "PUBLIC_THIRD_PARTY"
    LICENSED = "LICENSED"
    ENTERPRISE = "ENTERPRISE"
    SYNTHETIC = "SYNTHETIC"
    UNKNOWN = "UNKNOWN"


class ContractStructure(StrEnum):
    """
    Vessel charter / freight contract structure types.

    SPOT       — single-voyage spot market charter.
    COA        — Contract of Affreightment (volume-based, multi-voyage).
    TIME_CHARTER — time charter party (vessel hired for a time period).
    BAREBOAT   — bareboat charter (operator provides crew and management).
    """

    SPOT = "SPOT"
    COA = "COA"
    TIME_CHARTER = "TIME_CHARTER"
    BAREBOAT = "BAREBOAT"


class VesselSizeClass(StrEnum):
    """
    Standard bulk carrier size classes used in freight markets.

    These labels are market conventions rather than legal definitions.
    TideForge does not infer a vessel's class from unproven dimensions.
    """

    HANDYSIZE = "HANDYSIZE"
    HANDYMAX = "HANDYMAX"
    SUPRAMAX = "SUPRAMAX"
    ULTRAMAX = "ULTRAMAX"
    PANAMAX = "PANAMAX"
    KAMSARMAX = "KAMSARMAX"
    CAPESIZE = "CAPESIZE"
    NEWCASTLEMAX = "NEWCASTLEMAX"
    VLOC = "VLOC"


class Currency(StrEnum):
    """
    Currencies used in freight and procurement economics.

    USD — US Dollar (international freight benchmark)
    INR — Indian Rupee
    AUD — Australian Dollar
    ZAR — South African Rand
    BRL — Brazilian Real
    """

    USD = "USD"
    INR = "INR"
    AUD = "AUD"
    ZAR = "ZAR"
    BRL = "BRL"


class CommodityType(StrEnum):
    """
    Bulk commodity types relevant to Indian steel production.

    COKING_COAL    — metallurgical coking coal (primary blast furnace input).
    PCI_COAL       — pulverised coal injection coal (blast furnace supplement).
    THERMAL_COAL   — steam coal (power generation, not steel-specific).
    IRON_ORE_FINES — iron ore fines (sintering input).
    IRON_ORE_PELLETS — iron ore pellets (direct reduction input).
    LIMESTONE      — flux / sintering agent.
    DOLOMITE       — flux / sintering agent.
    """

    COKING_COAL = "COKING_COAL"
    PCI_COAL = "PCI_COAL"
    THERMAL_COAL = "THERMAL_COAL"
    IRON_ORE_FINES = "IRON_ORE_FINES"
    IRON_ORE_PELLETS = "IRON_ORE_PELLETS"
    LIMESTONE = "LIMESTONE"
    DOLOMITE = "DOLOMITE"
