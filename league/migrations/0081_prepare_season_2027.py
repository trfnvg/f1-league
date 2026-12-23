"""Install the 2027 calendar and preserve the original league's 2026 results."""
from datetime import date, datetime, time, timedelta
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from django.db import migrations
from django.utils import timezone


DATA = Path(__file__).resolve().parents[1] / "data"
MOSCOW = ZoneInfo("Europe/Moscow")
OPENS_AT = datetime(2027, 3, 5, 0, 0, tzinfo=MOSCOW)


def prepare_season(apps, schema_editor):
    db = schema_editor.connection.alias
    seasons = apps.get_model("league", "Season").objects.using(db)
    events = apps.get_model("league", "Event").objects.using(db)
    rounds = apps.get_model("league", "RaceCalendarRound").objects.using(db)
    drivers = apps.get_model("league", "DriverProfile").objects.using(db)
    league_seasons = apps.get_model("league", "LeagueSeason").objects.using(db)
    entries = apps.get_model("league", "LeagueSeasonEntry").objects.using(db)

    original = league_seasons.filter(season__year=2026,
        league__legacy_key="original-friends", league__archived_at__isnull=True).first()
    existing_scores = apps.get_model("league", "Score").objects.using(db)
    if original is None and not existing_scores.filter(event__season_year=2026).exists():
        return

    first_event = None
    snapshot = json.loads((DATA / "race_calendar_2027.json").read_text(encoding="utf-8"))
    for source in snapshot["rounds"]:
        values = {
            field: datetime.fromisoformat(value) if field.endswith("_at")
            else date.fromisoformat(value) if field in {"starts_on", "ends_on", "checked_on"}
            else value
            for field, value in source.items()
        }
        year = values.pop("season_year")
        number = values.pop("round_number")
        thursday = values["starts_on"] - timedelta(days=(values["starts_on"].weekday() - 3) % 7)
        deadline = min(datetime.combine(thursday, time(23, 59), MOSCOW), values["practice1_at"])
        event, _ = events.get_or_create(season_year=year, round_number=number, defaults={
            "name": values["title"], "circuit": values["circuit"], "deadline": deadline,
            "race_datetime": values["race_at"], "predictions_open_at": OPENS_AT,
            "qualifying_datetime": values["qualifying_at"] + timedelta(hours=1),
            "has_sprint": values["has_sprint"],
        })
        race, _ = rounds.get_or_create(season_year=year, circuit=values["circuit"],
            defaults={"round_number": number, **{k: v for k, v in values.items() if k != "circuit"}})
        if race.prediction_event_id is None and event.circuit == race.circuit:
            rounds.filter(pk=race.pk).update(prediction_event_id=event.pk)
        if number == 1 and event.circuit == race.circuit:
            first_event = event
    if first_event is None:
        raise ValueError("Невозможно открыть сезон 2027: первый этап занят другой трассой.")

    roster = json.loads((DATA / "driver_profiles_2027.json").read_text(encoding="utf-8"))
    for row in roster["drivers"]:
        drivers.get_or_create(season_year=2027, key=row["key"],
            defaults={field: value for field, value in row.items() if field != "key"})

    old_season, _ = seasons.get_or_create(year=2026, defaults={"title": "Fastlap 2026"})
    new_season, _ = seasons.get_or_create(year=2027, defaults={
        "title": "Fastlap 2027", "predictions_open_at": OPENS_AT,
        "predictions_deadline": first_event.deadline,
    })
    seasons.filter(pk=old_season.pk).update(is_archived=True, is_active=False)
    if not seasons.filter(is_active=True, year__gt=2027).exists():
        seasons.exclude(pk=new_season.pk).filter(is_active=True).update(is_active=False)
        seasons.filter(pk=new_season.pk, is_archived=False).update(is_active=True)

    if original is None:
        return
    followup, created = league_seasons.get_or_create(league_id=original.league_id,
        season_id=new_season.pk, defaults={
            "start_event_id": first_event.pk, "ruleset": original.ruleset,
            "is_legacy": original.is_legacy, "rules_version": original.rules_version,
        })
    if created:
        # Keep the existing member and role records. Only create fresh entry
        # rows, with eligibility determined by when this rollout actually runs.
        now = timezone.now()
        eligible_event = events.filter(season_year=2027, deadline__gt=now,
            round_number__gte=followup.start_event.round_number, status="open").order_by("round_number").first()
        if eligible_event:
            members = apps.get_model("league", "LeagueMembership").objects.using(db).filter(
                league_id=original.league_id, is_active=True, user__is_active=True)
            entries.bulk_create([
                entries.model(league_season_id=followup.pk, membership_id=member_id,
                              first_event_id=eligible_event.pk, entered_at=now)
                for member_id in members.values_list("pk", flat=True)
            ])


class Migration(migrations.Migration):
    dependencies = [("league", "0080_season_archive_and_forecast_opening")]
    operations = [migrations.RunPython(prepare_season, migrations.RunPython.noop)]
