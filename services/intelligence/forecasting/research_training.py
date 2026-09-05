"""Reproducible research-only Panamax-index training and artifact installation."""

from __future__ import annotations

import hashlib
import json
import pickle
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from domain.freight_forecasting import DatasetReadinessStatus
from domain.ml_forecasting import TargetDataRights, TargetFormulation
from forecasting.evaluation import FinalTestGuard, make_chronological_plan
from forecasting.features import (
    DryBulkCrossIndexPoint,
    FeatureVariant,
    build_supervised_examples,
)
from forecasting.pipeline import (
    ExperimentConfiguration,
    FrozenDevelopmentConfiguration,
    run_frozen_final_experiments,
    select_development_configuration,
)
from forecasting.readiness import assess_dataset_readiness
from forecasting.registry import load_freight_dataset_registry
from forecasting.source_ingestion import import_pink_sheet
from forecasting.target_ingestion import import_approved_pi_target

RESEARCH_WARNING = (
    "Historical Panamax market-index research forecast — not DBCT→Paradip freight "
    "USD/MT, not SAIL fixture data, and not a Baltic licensed production feed."
)


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def _rights(validation: dict[str, Any]) -> TargetDataRights:
    if validation.get("validation_status") != "EXACT_SEMANTIC_MATCH":
        raise ValueError("Official and received target data are not an exact semantic match.")
    if validation.get("use_policy") != "RESEARCH_EVALUATION_ONLY":
        raise ValueError("Research target use policy is missing or unexpected.")
    dataset = validation.get("dataset", {})
    if dataset.get("licence_spdx") != "CC-BY-4.0":
        raise ValueError("Expected CC BY 4.0 licence evidence is absent.")
    semantics = validation.get("column_semantics")
    if not isinstance(semantics, dict):
        raise ValueError("Validated target column semantics are absent.")
    return TargetDataRights(
        supplied_by="Mendeley Data public repository version 1",
        redistribution_permitted=True,
        intended_use="RESEARCH_EVALUATION_ONLY",
        column_semantics={str(key): str(value) for key, value in semantics.items()},
    )


def _selection_record(selection: FrozenDevelopmentConfiguration) -> dict[str, object]:
    return {
        "formulation": selection.formulation.value,
        "frozen_feature_variant": selection.feature_variant.value,
        "frozen_boost_rounds": selection.boost_rounds,
        "winning_validation_mae": selection.validation_mae,
        "candidates": [
            {
                **asdict(candidate),
                "formulation": candidate.formulation.value,
                "feature_variant": candidate.feature_variant.value,
            }
            for candidate in selection.candidates
        ],
    }


def train_research_artifacts(
    *,
    target_path: Path,
    pink_sheet_path: Path,
    validation_path: Path,
    output_dir: Path,
    created_at: datetime,
    config: ExperimentConfiguration | None = None,
) -> dict[str, object]:
    """Run development selection, one final access, and install derived artifacts."""
    if created_at.tzinfo is None or created_at.utcoffset() is None:
        raise ValueError("Artifact creation time must be timezone-aware.")
    config = config or ExperimentConfiguration()
    registry = load_freight_dataset_registry()
    if len(registry.entries) != 1:
        raise ValueError("Research training requires exactly one installed target dataset.")
    manifest = registry.entries[0].manifest
    validation: dict[str, Any] = json.loads(validation_path.read_text(encoding="utf-8"))
    raw_target_payload = target_path.read_bytes()
    imported = import_approved_pi_target(
        target_path,
        manifest=manifest,
        rights=_rights(validation),
    )
    readiness = assess_dataset_readiness(manifest, imported.market_observations(manifest))
    if readiness.status not in {
        DatasetReadinessStatus.READY,
        DatasetReadinessStatus.READY_WITH_WARNINGS,
    }:
        raise ValueError("Target readiness does not permit research training.")

    pink = import_pink_sheet(pink_sheet_path)
    macro = tuple(
        item
        for item in pink.observations
        if item.series_id in {"WB_BRENT", "WB_COAL_AUSTRALIAN"}
    )
    cross = tuple(
        DryBulkCrossIndexPoint(row.observed_on, row.hsi, row.si, row.ci)
        for row in imported.rows
    )
    selections = tuple(
        select_development_configuration(
            points=imported.pi_points,
            formulation=formulation,
            external_observations=macro,
            cross_index_points=cross,
            config=config,
        )
        for formulation in (
            TargetFormulation.FUTURE_INDEX_LEVEL,
            TargetFormulation.FUTURE_LOG_RETURN,
        )
    )

    guard = FinalTestGuard()
    completed = run_frozen_final_experiments(
        points=imported.pi_points,
        frozen_configurations=selections,
        external_observations=macro,
        cross_index_points=cross,
        manifest=manifest,
        rights=_rights(validation),
        raw_target_payload=raw_target_payload,
        created_at=created_at,
        final_test_guard=guard,
        config=config,
    )
    if not guard.consumed:
        raise RuntimeError("Final chronological test guard was not consumed.")

    level_selection = next(
        item
        for item in selections
        if item.formulation == TargetFormulation.FUTURE_INDEX_LEVEL
    )
    level_completed = next(
        item
        for item in completed
        if item.evaluation.target_formulation == TargetFormulation.FUTURE_INDEX_LEVEL
    )
    level_examples = build_supervised_examples(
        imported.pi_points,
        horizon_observations=config.horizon_observations,
        formulation=TargetFormulation.FUTURE_INDEX_LEVEL,
        external_observations=(
            macro
            if level_selection.feature_variant == FeatureVariant.EXTERNAL_MACRO
            else ()
        ),
        cross_index_points=(
            cross
            if level_selection.feature_variant != FeatureVariant.PI_HISTORY_ONLY
            else ()
        ),
        feature_variant=level_selection.feature_variant,
    )
    plan = make_chronological_plan(
        len(level_examples),
        horizon_observations=config.horizon_observations,
        minimum_train_size=config.minimum_train_size,
        validation_size=config.validation_size,
        final_test_size=config.final_test_size,
        step_size=config.walk_forward_step,
    )
    serving_examples = {
        example.prediction_date.isoformat(): {
            "target_date": example.target_date.isoformat(),
            "feature_names": example.feature_names,
            "feature_values": example.feature_values,
        }
        for example in level_examples[plan.final_test_start : plan.final_test_end]
    }
    model_payload = pickle.dumps(
        {
            "schema_version": "1.0",
            "point_model": level_completed.point_model,
            "quantile_model": level_completed.quantile_model,
            "serving_examples": serving_examples,
        },
        protocol=5,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    evaluation_dir = output_dir / "evaluations"
    model_dir = output_dir / "models"
    evaluation_dir.mkdir(exist_ok=True)
    model_dir.mkdir(exist_ok=True)
    evaluations: dict[str, dict[str, object]] = {}
    evaluation_files: dict[str, str] = {}
    for result in completed:
        key = result.evaluation.target_formulation.value.lower()
        record = result.evaluation.model_dump(mode="json")
        path = evaluation_dir / f"panamax_pi_h14_{key}.json"
        payload = _json_bytes(record)
        path.write_bytes(payload)
        evaluations[key] = record
        evaluation_files[key] = path.as_posix()

    model_path = model_dir / "panamax_pi_h14_sklearn_gbr_v1.pkl"
    model_path.write_bytes(model_payload)
    development_path = output_dir / "panamax_pi_h14_development_selection.json"
    development = {
        "schema_version": "1.0",
        "selection_policy": (
            "Lowest aggregate walk-forward validation MAE within each target "
            "formulation; final holdout unread during selection."
        ),
        "config": asdict(config),
        "selections": [_selection_record(item) for item in selections],
    }
    development_path.write_bytes(_json_bytes(development))

    metadata = {
        "schema_version": "1.0",
        "artifact_status": (
            "RESEARCH_EVALUATION_ONLY — TARGET PROVENANCE RESOLVED TO OPEN "
            "RESEARCH SOURCE"
        ),
        "warning": RESEARCH_WARNING,
        "created_at": created_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "dataset": {
            "dataset_id": manifest.dataset_id,
            "dataset_version": manifest.dataset_version,
            "received_sha256": manifest.content_sha256,
            "official_sha256": validation["official_file"]["sha256"],
            "doi": validation["dataset"]["doi"],
            "source_url": validation["dataset"]["source_url"],
            "licence": validation["dataset"]["licence_spdx"],
            "attribution": validation["attribution"],
        },
        "target": "Baltic Panamax Index (PI)",
        "unit": "INDEX_POINTS",
        "horizon_observations": config.horizon_observations,
        "effective_pi_observations": len(imported.pi_points),
        "cti_missing_observations": sum(row.cti is None for row in imported.rows),
        "excluded_features": ["DTI", "CTI", "WTI_DCOILWTICO"],
        "development": development,
        "evaluations": evaluations,
        "installed_model": {
            "model_id": "gradient-boosting-panamax-pi-h14",
            "model_version": level_completed.evaluation.model_version,
            "feature_set_version": level_completed.evaluation.feature_set_version,
            "training_cutoff": level_completed.evaluation.final_training_cutoff.isoformat(),
            "model_file": model_path.as_posix(),
            "model_sha256": _sha256(model_payload),
            "evaluation_file": evaluation_files["future_index_level"],
            "serving_mode": "FINAL_HOLDOUT_HISTORICAL_REPLAY",
            "serving_as_of_dates": sorted(serving_examples),
        },
        "limitations": [*manifest.known_limitations, RESEARCH_WARNING],
    }
    metadata_path = output_dir / "panamax_pi_h14_research_artifact.json"
    metadata_payload = _json_bytes(metadata)
    metadata_path.write_bytes(metadata_payload)
    return {
        "metadata_path": metadata_path.as_posix(),
        "metadata_sha256": _sha256(metadata_payload),
        "model_path": model_path.as_posix(),
        "model_sha256": _sha256(model_payload),
        "evaluation_files": evaluation_files,
        "development_path": development_path.as_posix(),
        "results": evaluations,
    }
