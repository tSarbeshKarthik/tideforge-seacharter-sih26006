"""
Tests — Domain Enum Validation
SIH2026 · SIH26006

Verify all enum members exist and have correct string values.
"""


from domain.enums import (
    CommodityType,
    ContractStructure,
    Currency,
    DecisionRecommendation,
    FeasibilityStatus,
    ProvenanceQuality,
    RiskProfile,
    VesselSizeClass,
)


class TestFeasibilityStatus:
    def test_all_members_present(self) -> None:
        members = {e.value for e in FeasibilityStatus}
        assert "FEASIBLE" in members
        assert "CONDITIONAL" in members
        assert "REJECTED" in members
        assert "UNKNOWN" in members

    def test_str_enum_values(self) -> None:
        assert FeasibilityStatus.FEASIBLE == "FEASIBLE"
        assert FeasibilityStatus.REJECTED == "REJECTED"


class TestDecisionRecommendation:
    def test_all_members_present(self) -> None:
        members = {e.value for e in DecisionRecommendation}
        assert "FIX" in members
        assert "WAIT" in members
        assert "PARTIAL_FIX" in members

    def test_str_enum_values(self) -> None:
        assert DecisionRecommendation.FIX == "FIX"
        assert DecisionRecommendation.WAIT == "WAIT"
        assert DecisionRecommendation.PARTIAL_FIX == "PARTIAL_FIX"


class TestRiskProfile:
    def test_all_members_present(self) -> None:
        members = {e.value for e in RiskProfile}
        assert "COST_FOCUSED" in members
        assert "BALANCED" in members
        assert "SUPPLY_SECURITY" in members


class TestProvenanceQuality:
    def test_all_members_present(self) -> None:
        members = {e.value for e in ProvenanceQuality}
        assert "AUTHORITATIVE" in members
        assert "PUBLIC_THIRD_PARTY" in members
        assert "LICENSED" in members
        assert "ENTERPRISE" in members
        assert "SYNTHETIC" in members
        assert "UNKNOWN" in members

    def test_six_members_exactly(self) -> None:
        assert len(ProvenanceQuality) == 6


class TestVesselSizeClass:
    def test_capesize_present(self) -> None:
        assert VesselSizeClass.CAPESIZE == "CAPESIZE"

    def test_panamax_present(self) -> None:
        assert VesselSizeClass.PANAMAX == "PANAMAX"


class TestCurrency:
    def test_usd_present(self) -> None:
        assert Currency.USD == "USD"

    def test_inr_present(self) -> None:
        assert Currency.INR == "INR"


class TestCommodityType:
    def test_coking_coal_present(self) -> None:
        assert CommodityType.COKING_COAL == "COKING_COAL"


class TestContractStructure:
    def test_spot_present(self) -> None:
        assert ContractStructure.SPOT == "SPOT"

    def test_coa_present(self) -> None:
        assert ContractStructure.COA == "COA"
