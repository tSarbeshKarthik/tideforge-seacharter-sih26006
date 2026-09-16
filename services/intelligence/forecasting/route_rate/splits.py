"""Calendar rolling origins, grouped purging, and a final test never used for selection."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from domain.route_rate_forecasting import FoldManifest, TemporalSplitConfig
from forecasting.route_rate.dataset import RouteRateDataset
from forecasting.route_rate.features import TrainingExample


@dataclass(frozen=True)
class TemporalFold:
    manifest: FoldManifest
    training: tuple[TrainingExample, ...]
    evaluation: tuple[TrainingExample, ...]


def midnight(day: date) -> datetime:
    return datetime.combine(day, datetime.min.time(), UTC)


def rolling_splits(
    examples: tuple[TrainingExample, ...],
    dataset: RouteRateDataset,
    config: TemporalSplitConfig,
) -> tuple[TemporalFold, ...]:
    examples = tuple(sorted(examples, key=lambda e: (e.context.request.as_of, e.group_id)))
    end = midnight(config.evaluation_end + timedelta(days=1))
    if end > dataset.as_of:
        raise ValueError("Evaluation labels must be available by dataset as_of.")
    gap = timedelta(days=config.embargo_days)
    test_start = end - timedelta(days=config.final_test_days)
    calibration_end = test_start - gap
    calibration_start = calibration_end - timedelta(days=config.calibration_days)
    training_cutoff = calibration_start - gap
    validation_end = training_cutoff
    periods: list[tuple[str, datetime, datetime, datetime]] = []
    for index in range(config.validation_folds):
        finish = validation_end - timedelta(
            days=config.validation_days * (config.validation_folds - index - 1)
        )
        start = finish - timedelta(days=config.validation_days)
        periods.append(("VALIDATION", start, finish, start - gap))
    periods.extend(
        (
            ("CALIBRATION", calibration_start, calibration_end, training_cutoff),
            ("FINAL_TEST", test_start, end, training_cutoff),
        )
    )
    folds = []
    for index, (role, start, finish, cutoff) in enumerate(periods):
        beginning = midnight(dataset.scope.training_start)
        if config.training_window_days is not None:
            beginning = max(beginning, cutoff - timedelta(days=config.training_window_days))
        if (cutoff - beginning).days < config.minimum_training_days:
            raise ValueError("INSUFFICIENT_EVIDENCE: minimum calendar training window not met.")
        evaluated = tuple(
            e
            for e in examples
            if start.date() <= e.fixture.fixture_date < finish.date()
            and start <= e.context.request.as_of < finish
            and e.fixture.label_available_at <= finish
        )
        groups = {e.group_id for e in evaluated}
        potential = tuple(
            e
            for e in examples
            if beginning.date() <= e.fixture.fixture_date < cutoff.date()
            and e.fixture.label_available_at <= cutoff
            and e.context.request.as_of < cutoff
        )
        train = tuple(e for e in potential if e.group_id not in groups)
        # Entire target/laycan groups are purged if a COA shipment overlaps the holdout origin.
        purge_origin = calibration_start if role == "FINAL_TEST" else start
        safe = tuple(e for e in train if midnight(e.fixture.laycan_end) < purge_origin - gap)
        manifest = FoldManifest(
            fold_id=f"{role.lower()}-{index + 1}",
            role=role,  # type: ignore[arg-type]
            training_start=beginning,
            training_cutoff=cutoff,
            evaluation_start=start,
            evaluation_end=finish,
            training_groups=tuple(sorted({e.group_id for e in safe})),
            evaluation_groups=tuple(sorted(groups)),
            training_fixture_count=len({e.group_id for e in safe}),
            evaluation_fixture_count=len(groups),
            excluded_unavailable_label_count=sum(
                start.date() <= e.fixture.fixture_date < finish.date()
                and e.fixture.label_available_at > finish
                for e in examples
            ),
            excluded_forecast_origin_count=sum(
                start.date() <= e.fixture.fixture_date < finish.date()
                and e.context.request.as_of < start
                for e in examples
            ),
            excluded_overlap_count=len(potential) - len(safe),
            dataset_fingerprint=dataset.fingerprint,
            scope_id=dataset.scope.scope_id,
        )
        folds.append(TemporalFold(manifest, safe, evaluated))
    return tuple(folds)
