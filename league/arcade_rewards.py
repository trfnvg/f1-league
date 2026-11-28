import secrets
from datetime import timedelta

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from .models import (
    DRIVER_CHOICES,
    ArcadeAttempt,
    ArcadeGameClosure,
    ArcadeRecord,
    ArcadeSettings,
    ArcadeTrophyAward,
    ArcadeWheelSpin,
    DoodleAttempt,
    Event,
    LightsOutAttempt,
    MinesweeperAttempt,
    PlayerWildcard,
    Prediction,
    TetrisAttempt,
)
from .crazy_jury import crazy_vote_is_open


WHEEL_SECTORS = (
    {
        "key": ArcadeWheelSpin.Prize.PIT_WALL,
        "label": "ПИТ-УОЛЛ +2",
        "title": "Бонус пит-уолла",
        "description": "К твоей сумме за этап добавятся +2 очка — независимо от точности прогнозов.",
        "weight": 25,
        "color": "#f1bd4b",
    },
    {
        "key": ArcadeWheelSpin.Prize.CARD_BOOST,
        "label": "КАРТА +3",
        "title": "ДРС личной карты",
        "description": "Если ответ на твоей карте этапа окажется верным, получишь ещё +3 очка поверх обычных очков за карту.",
        "weight": 20,
        "color": "#55d69e",
    },
    {
        "key": ArcadeWheelSpin.Prize.PODIUM_EDIT,
        "label": "АПДЕЙТ\nПОДИУМА",
        "title": "Апдейт подиума",
        "description": "Сразу после прокрутки и до старта гонки замени одного пилота в P1, P2 или P3. Нельзя повторить пилота из другого слота.",
        "weight": 20,
        "color": "#4389e8",
    },
    {
        "key": ArcadeWheelSpin.Prize.VA_BANK,
        "label": "ВА-БАНК\n+4 / −1",
        "title": "Ва-банк",
        "description": "После прокрутки, но до старта гонки выбери один сохранённый прогноз: +4 за верный ответ или −1 за неверный.",
        "weight": 15,
        "color": "#a47be8",
    },
    {
        "key": ArcadeWheelSpin.Prize.RUEL_V_GOVNE,
        "label": "РУЛЬ\nВ ГОВНЕ",
        "title": "Руль в говне",
        "description": "Выбери участника этапа: из его итоговой суммы снимутся 3 очка. Штраф учитывается при сравнении в дуэли.",
        "weight": 10,
        "color": "#ee674f",
    },
    {
        "key": ArcadeWheelSpin.Prize.CRAZY_BLOCK,
        "label": "БЛОК\nCRAZY",
        "title": "Блок Crazy",
        "description": "Выбери участника с Crazy Prediction. Если судья засчитает его прогноз, вместо +5 за него будет 0 очков.",
        "weight": 10,
        "color": "#d84c80",
    },
)

WHEEL_PRIZE_BY_KEY = {sector["key"]: sector for sector in WHEEL_SECTORS}
WHEEL_WINDOW = timedelta(days=7)
ARCADE_TROPHY_GAME_KEY = "pit_lane_flight"


class ArcadeWheelError(ValueError):
    pass


def arcade_wheel_event(season_year, now=None):
    """Compatibility for callers outside the library; use the selected event."""
    settings = ArcadeSettings.objects.select_related("competition_event").filter(pk=1).first()
    event = settings.competition_event if settings and settings.competition_opened_at else None
    return event if event and event.season_year == season_year else None


def best_event_arcade_attempt(
    event, *, through=None, game_key=ArcadeSettings.Game.FLAPPY, opened_at=None,
):
    """Return the event leader, optionally limited to an admin-opened contest window."""
    if not event:
        return None
    if game_key == "vegas":
        # Vegas has its own balance standings and shop, never the prize wheel.
        return None
    through = min(through or timezone.now(), event.deadline)
    window_start = opened_at or event.deadline - WHEEL_WINDOW
    eligible_users = Prediction.objects.filter(event=event).values("user_id")
    eligible = {
        "is_excluded": False,
        "user_id__in": eligible_users,
        "user__is_active": True,
        "user__is_staff": False,
        "finished_at__gte": window_start,
        "finished_at__lte": through,
    }
    from .models import ArcadeCompetition
    contest = ArcadeCompetition.objects.filter(event=event, game_key=game_key).first()
    if contest:
        eligible["competition_id"] = contest.pk
    if game_key == ArcadeSettings.Game.DOODLE_JUMP:
        return (
            DoodleAttempt.objects.filter(**eligible, score__isnull=False)
            .select_related("user")
            .order_by("-score", "finished_at", "user__username")
            .first()
        )
    if game_key == ArcadeSettings.Game.TETRIS:
        return (TetrisAttempt.objects.filter(**eligible, score__isnull=False)
                .select_related("user").order_by("-score", "finished_at", "user__username").first())
    if game_key == ArcadeSettings.Game.LIGHTS_OUT:
        return (LightsOutAttempt.objects.filter(competition=contest,
                user_id__in=eligible_users, user__is_staff=False, user__is_active=True,
                started_at__gte=window_start, started_at__lt=event.deadline,
                finished_at__lte=through, score__isnull=False)
                .select_related("user").order_by("score", "finished_at", "user_id").first()) if contest else None
    if game_key == ArcadeSettings.Game.MINESWEEPER:
        return (
            MinesweeperAttempt.objects.filter(
                **eligible,
                completed=True,
                elapsed_ms__isnull=False,
            )
            .select_related("user")
            .annotate(score=F("elapsed_ms"))
            .order_by("elapsed_ms", "finished_at", "user__username")
            .first()
        )
    attempts = event_arcade_attempts(event, through=through, opened_at=opened_at)
    if contest:
        attempts = attempts.filter(competition=contest)
    return attempts.first()


def event_arcade_attempts(event, *, through=None, opened_at=None):
    if through is None:
        through = timezone.now()
    window_start = opened_at or event.deadline - WHEEL_WINDOW
    eligible_users = Prediction.objects.filter(event=event).values("user_id")
    return (
        ArcadeAttempt.objects.filter(
            is_excluded=False,
            user_id__in=eligible_users,
            user__is_active=True,
            user__is_staff=False,
            finished_at__gte=window_start,
            finished_at__lte=min(through, event.deadline),
            score__isnull=False,
        )
        .select_related("user")
        .order_by("-score", "finished_at", "user__username")
    )


def get_or_create_arcade_game_closure(season_year, now=None):
    """Freeze the manually selected Pit Lane Flight event after its deadline."""
    now = now or timezone.now()
    with transaction.atomic():
        closure = ArcadeGameClosure.objects.filter(
            game_key=ARCADE_TROPHY_GAME_KEY,
            season_year=season_year,
        ).select_related("event", "winner").first()
        if closure:
            return closure, False

        arcade_settings = ArcadeSettings.objects.filter(pk=1).select_related("competition_event").first()
        event = arcade_settings.competition_event if arcade_settings else None
        opened_at = arcade_settings.competition_opened_at if arcade_settings else None
        if (
            not event
            or event.season_year != season_year
            or not opened_at
            or arcade_settings.active_game != ArcadeSettings.Game.FLAPPY
            or event.deadline > now
        ):
            return None, False

        award, _ = award_event_arcade_trophy(event, now=now, opened_at=opened_at)
        attempt = best_event_arcade_attempt(
            event,
            through=event.deadline,
            game_key=ArcadeSettings.Game.FLAPPY,
            opened_at=opened_at,
        )
        winner = award.player if award else (attempt.user if attempt else None)
        score = attempt.score if attempt and winner and attempt.user_id == winner.id else None
        attempts = award.attempts if award else 0
        closure, created = ArcadeGameClosure.objects.get_or_create(
            game_key=ARCADE_TROPHY_GAME_KEY,
            season_year=season_year,
            defaults={
                "event": event,
                "winner": winner,
                "winner_score": score,
                "attempts": attempts,
                "closed_at": event.deadline,
            },
        )
        return closure, created


def closed_event_arcade_leaderboard(event, user=None, *, opened_at=None):
    if not event:
        return {
            "records": [],
            "total_attempts": 0,
            "rank": None,
            "own_record": None,
            "record": 0,
            "attempts": 0,
        }

    attempts = list(event_arcade_attempts(event, through=event.deadline, opened_at=opened_at))
    best_by_user = {}
    for attempt in attempts:
        best_by_user.setdefault(attempt.user_id, attempt)

    ordered_best = list(best_by_user.values())
    record_counts = dict(
        ArcadeRecord.objects.filter(user_id__in=best_by_user)
        .values_list("user_id", "total_attempts")
    )
    missing_record_user_ids = set(best_by_user) - set(record_counts)
    fallback_counts = {
        user_id: ArcadeAttempt.objects.filter(user_id=user_id, is_excluded=False).count()
        for user_id in missing_record_user_ids
    }
    rows = [
        {
            "username": attempt.user.get_full_name().strip() or attempt.user.username,
            "score": attempt.score,
            "attempts": record_counts.get(attempt.user_id, fallback_counts.get(attempt.user_id, 0)),
            "rank": index,
            "is_current_user": bool(user and user.is_authenticated and attempt.user_id == user.id),
        }
        for index, attempt in enumerate(ordered_best, start=1)
    ]
    own_record = next((row for row in rows if row["is_current_user"]), None)
    total_attempts = ArcadeRecord.objects.filter(user__is_staff=False).aggregate(total=Sum("total_attempts"))["total"] or 0
    total_attempts += sum(fallback_counts.values())
    return {
        "records": rows[:10],
        "total_attempts": total_attempts,
        "rank": own_record["rank"] if own_record else None,
        "own_record": own_record,
        "record": own_record["score"] if own_record else 0,
        "attempts": own_record["attempts"] if own_record else 0,
    }


def award_event_arcade_trophy(event, now=None, *, opened_at=None):
    """Award one Pit Lane Flight trophy to this event's deadline-period winner."""
    now = now or timezone.now()
    if not event or now < event.deadline:
        return None, False

    with transaction.atomic():
        locked_event = Event.objects.select_for_update().get(pk=event.pk)
        existing = ArcadeTrophyAward.objects.filter(
            event=locked_event,
            game_key=ARCADE_TROPHY_GAME_KEY,
        ).first()
        if existing:
            return existing, False

        attempt = best_event_arcade_attempt(
            locked_event,
            through=locked_event.deadline,
            game_key=ArcadeSettings.Game.FLAPPY,
            opened_at=opened_at,
        )
        if not attempt:
            return None, False

        attempts_at_deadline = ArcadeRecord.objects.filter(user_id=attempt.user_id).values_list(
            "total_attempts", flat=True
        ).first()
        if attempts_at_deadline is None:
            attempts_at_deadline = ArcadeAttempt.objects.filter(
                is_excluded=False,
                user_id=attempt.user_id,
                started_at__lte=locked_event.deadline,
            ).count()
        award, created = ArcadeTrophyAward.objects.get_or_create(
            event=locked_event,
            game_key=ARCADE_TROPHY_GAME_KEY,
            defaults={
                "player": attempt.user,
                "game_name": "Pit Lane Flight",
                "trophy_name": "Банана Леклер",
                "attempts": attempts_at_deadline,
                "awarded_at": locked_event.deadline,
            },
        )
        return award, created


def award_due_arcade_trophies(season_year, now=None):
    """Close the game's single competition and persist its winner after a deadline."""
    _, created = get_or_create_arcade_game_closure(season_year, now=now)
    return int(created)


def wheel_window_is_open(event, now=None):
    contest = getattr(event, "arcade_competition", None)
    if contest and contest.game_key == "vegas":
        return False
    now = now or timezone.now()
    return bool(
        event
        and event.status != Event.Status.SCORED
        and now >= event.deadline
        and (not event.race_datetime or now < event.race_datetime)
    )


def podium_edit_is_open(event, now=None):
    # The winner can prepare the podium update as soon as the wheel opens.
    # Qualification is no longer a gate: the only hard boundary is race start.
    return wheel_window_is_open(event, now)


def _draw_prize():
    target = secrets.randbelow(sum(sector["weight"] for sector in WHEEL_SECTORS))
    for sector in WHEEL_SECTORS:
        target -= sector["weight"]
        if target < 0:
            return sector["key"]
    return WHEEL_SECTORS[-1]["key"]


@transaction.atomic
def spin_event_wheel(event, user, now=None):
    now = now or timezone.now()
    locked_event = Event.objects.select_for_update().get(pk=event.pk)
    if not wheel_window_is_open(locked_event, now):
        raise ArcadeWheelError("Колесо открывается после дедлайна и закрывается перед стартом гонки.")

    settings = ArcadeSettings.objects.filter(pk=1).first()
    if not settings or settings.competition_event_id != locked_event.pk or not settings.competition_opened_at:
        raise ArcadeWheelError("Администратор ещё не открыл зачёт для этого этапа.")
    game_key = settings.active_game
    attempt = best_event_arcade_attempt(
        locked_event,
        through=locked_event.deadline,
        game_key=game_key,
        opened_at=settings.competition_opened_at,
    )
    if not attempt:
        raise ArcadeWheelError("За выбранный этап пока нет засчитанных попыток участников.")
    if attempt.user_id != user.id:
        raise ArcadeWheelError("Прокрутить колесо может только победитель зачёта выбранного этапа.")

    existing = ArcadeWheelSpin.objects.filter(event=locked_event).first()
    if existing:
        return existing, False

    spin = ArcadeWheelSpin.objects.create(
        event=locked_event,
        winner=attempt.user,
        winner_score=attempt.score,
        prize=_draw_prize(),
    )
    return spin, True


PREDICTION_FIELDS = (
    ("p1", "Победитель гонки"),
    ("p2", "Пилот на P2"),
    ("p3", "Пилот на P3"),
    ("pole", "Обладатель поула"),
    ("fastest_lap", "Fastest Lap"),
    ("driver_of_day", "Driver of the Day"),
    ("safety_car_count", "Количество Safety Car"),
    ("dnf_count", "Количество DNF"),
    ("sprint_qualifying_winner", "Квалификация к спринту"),
    ("sprint_winner", "Победитель спринта"),
    ("crazy_prediction", "Crazy Prediction"),
)


def available_va_bank_fields(event, user, now=None):
    prediction = Prediction.objects.filter(event=event, user=user).first()
    if not prediction:
        return []
    fields = []
    for key, label in PREDICTION_FIELDS:
        if key == "crazy_prediction" and crazy_vote_is_open(event, now):
            continue
        if key.startswith("sprint_") and not event.has_sprint:
            continue
        value = getattr(prediction, key, None)
        if value not in (None, ""):
            fields.append({"key": key, "label": label})
    wildcard = PlayerWildcard.objects.filter(event=event, user=user).first()
    if wildcard and wildcard.selected_option:
        fields.append({"key": "wildcard", "label": "Личная карта этапа"})
    return fields


def va_bank_answer_is_correct(prediction, result, field_key, wildcard=None):
    if field_key == "wildcard":
        return bool(wildcard and wildcard.is_correct)
    if field_key in {"safety_car_count", "dnf_count"}:
        return getattr(prediction, field_key) == getattr(result, field_key)
    if field_key == "driver_of_day":
        predicted = str(prediction.driver_of_day or "").strip().lower()
        actual_values = getattr(result, "driver_of_day_multiple", None) or []
        if not actual_values and result.driver_of_day:
            actual_values = [result.driver_of_day]
        return bool(predicted and predicted in {str(value).strip().lower() for value in actual_values})
    if field_key == "crazy_prediction":
        return bool((prediction.crazy_prediction or "").strip() and prediction.crazy_prediction_approved)
    if field_key in {"p1", "p2", "p3", "pole", "fastest_lap", "sprint_qualifying_winner", "sprint_winner"}:
        predicted = str(getattr(prediction, field_key, "") or "").strip().lower()
        actual = str(getattr(result, field_key, "") or "").strip().lower()
        return bool(predicted and actual and predicted == actual)
    return False


def _score_window_open(event, now):
    return wheel_window_is_open(event, now)


def _target_prediction(event, user_id, *, must_have_crazy=False):
    prediction = Prediction.objects.select_related("user").filter(
        event=event,
        user_id=user_id,
        user__is_active=True,
        user__is_staff=False,
    ).first()
    if prediction is None:
        raise ArcadeWheelError("Выбранный игрок не отправил прогноз на этот этап.")
    if must_have_crazy and not (prediction.crazy_prediction or "").strip():
        raise ArcadeWheelError("У выбранного игрока нет Crazy Prediction на этот этап.")
    return prediction


@transaction.atomic
def activate_event_wheel_prize(event, user, payload, now=None):
    now = now or timezone.now()
    locked_event = Event.objects.select_for_update().get(pk=event.pk)
    if not _score_window_open(locked_event, now):
        raise ArcadeWheelError("Приз нужно активировать до старта гонки.")

    spin = ArcadeWheelSpin.objects.select_for_update().filter(event=locked_event).first()
    if not spin or spin.winner_id != user.id:
        raise ArcadeWheelError("Этот приз доступен только победителю аркадного зачёта выбранного этапа.")
    if spin.activated_at:
        raise ArcadeWheelError("Приз уже активирован.")

    activation_data = {}
    target_user = None

    if spin.prize == ArcadeWheelSpin.Prize.PODIUM_EDIT:
        if not podium_edit_is_open(locked_event, now):
            raise ArcadeWheelError("Апдейт подиума можно применить после дедлайна и до старта гонки.")
        prediction = Prediction.objects.select_for_update().filter(
            event=locked_event,
            user=user,
        ).first()
        if prediction is None:
            raise ArcadeWheelError("Для апдейта подиума сначала нужен твой прогноз на этап.")
        slot = str(payload.get("slot", "")).strip()
        driver = str(payload.get("driver", "")).strip()
        if slot not in ("p1", "p2", "p3") or driver not in dict(DRIVER_CHOICES):
            raise ArcadeWheelError("Выбери место подиума и пилота из списка.")
        other_drivers = {
            getattr(prediction, field)
            for field in ("p1", "p2", "p3")
            if field != slot
        }
        if driver == getattr(prediction, slot) or driver in other_drivers:
            raise ArcadeWheelError("Новый пилот должен отличаться от текущего прогноза подиума.")
        activation_data = {
            "slot": slot,
            "old_driver": getattr(prediction, slot),
            "new_driver": driver,
        }
        setattr(prediction, slot, driver)
        prediction.save(update_fields=(slot,))

    elif spin.prize == ArcadeWheelSpin.Prize.VA_BANK:
        field_key = str(payload.get("field", "")).strip()
        fields = available_va_bank_fields(locked_event, user, now=now)
        if field_key not in {field["key"] for field in fields}:
            raise ArcadeWheelError("Выбери один из своих сохранённых прогнозов для Ва-банка.")
        activation_data = {"field": field_key}

    elif spin.prize in (ArcadeWheelSpin.Prize.RUEL_V_GOVNE, ArcadeWheelSpin.Prize.CRAZY_BLOCK):
        try:
            target_id = int(payload.get("target_user"))
        except (TypeError, ValueError) as exc:
            raise ArcadeWheelError("Выбери участника для эффекта.") from exc
        if target_id == user.id:
            raise ArcadeWheelError("Нельзя выбрать самого себя.")
        target_prediction = _target_prediction(
            locked_event,
            target_id,
            must_have_crazy=spin.prize == ArcadeWheelSpin.Prize.CRAZY_BLOCK,
        )
        target_user = target_prediction.user

    spin.target_user = target_user
    spin.activation_data = activation_data
    spin.activated_at = now
    spin.save(update_fields=("target_user", "activation_data", "activated_at"))
    return spin
